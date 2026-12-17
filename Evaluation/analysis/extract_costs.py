"""
Extract per-item cost data from the Langfuse traces of the registered runs (ANALYSIS_PLAN.md, Section 6).

For every planned item of every run in the run registry of analyze_results.py, this script records the
trace, the number of LLM calls (GENERATION observations), the input and output tokens and the run time,
together with the information needed to judge whether the trace is complete and how many calls reached
their output token limit (truncation check). For items that were rerun
after an LLM service error, the trace of the rerun is used.

Read-only: only list and get calls of the Langfuse public API are made, through the Langfuse SDK.
The Langfuse keys are read from .env and never printed. Observation inputs and outputs are not
downloaded (field groups core, basic and usage only). The server runs Langfuse v4 in events_only mode,
where GET /api/public/traces/{id} is not available; run time is therefore taken from the experiment
item (end - start) and checked against the time span of the trace's observations.

Usage (from the project root, in the project's virtual environment):
    python -B -m Evaluation.analysis.extract_costs --split development
Outputs: results/costs/<split>/costs_items.csv and results/costs/<split>/diagnostics.md
"""

import argparse
import csv
import datetime as dt
import json
import re
import sys
import time
from collections import Counter, defaultdict

from dotenv import load_dotenv

from Evaluation.analysis.analyze_results import (
    DATASETS, PROJECT_ROOT, REGISTRY, SPLIT_DIR, AnalysisError, find_record, load_manifest_ids, load_run,
)

ENV_FILE = PROJECT_ROOT / ".env"
OUTPUT_DIR = PROJECT_ROOT / "results" / "costs"
LOG_TIME = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),(\d{3}) - ")
STARTED = re.compile(r"\] sample=(\S+) Started")


def input_tokens(usage):
    """
    Input tokens of one call. Langfuse may split them by caching (input, input_cache_read,
    input_cache_creation; e.g. OpenAI models through OpenRouter); all parts are added up.
    """
    return sum(v for k, v in (usage or {}).items() if k == "input" or k.startswith("input_"))


def output_tokens(usage):
    """
    Output tokens of one call, reasoning included. Langfuse may report reasoning tokens separately
    (output, output_reasoning; e.g. OpenAI models through OpenRouter); all parts are added up.
    """
    return sum(v for k, v in (usage or {}).items() if k == "output" or k.startswith("output_"))


def usage_matches_total(usage):
    """True if input and output parts add up to the reported total (or no total is reported)."""
    usage = usage or {}
    return "total" not in usage or input_tokens(usage) + output_tokens(usage) == usage["total"]
# An export failure within this many seconds after an item started may also have lost spans of the
# previous item, because spans are exported in batches.
PREVIOUS_ITEM_WINDOW_S = 15
# Output token limits per LLM call (truncation check). Calls inside these nodes use the agent's
# reasoning LLM, whose limit is reasoning_max_tokens from the run record's agent_config; all other calls
# use the default limit set in agent/<agent>/<agent>/utils.py (max_tokens=2000). A call counts as having
# reached its limit when its output tokens (reasoning included) are >= the limit, the same rule as
# _reached_output_limit in ARK-V2.
REASONING_NODES = {"reasoning", "generate_answer"}
DEFAULT_OUTPUT_LIMIT = 2000


# ======================================================================
# Langfuse access
# ======================================================================


def call(function, **kwargs):
    """Call one SDK method; retry once after a short pause."""
    try:
        return function(**kwargs)
    except Exception:  # noqa: BLE001 - any transport error gets one retry
        time.sleep(2)
        return function(**kwargs)


def experiment_items(api, experiment_id, from_time):
    items, cursor = [], None
    while True:
        page = call(api.experiments.list_items, from_start_time=from_time, experiment_id=experiment_id,
                    fields="core", limit=100, cursor=cursor)
        items.extend(page.data)
        cursor = page.meta.cursor
        if not cursor or not page.data:
            return items


def observations(api, trace_id):
    result, cursor = [], None
    while True:
        page = call(api.observations.get_many, trace_id=trace_id, fields="core,basic,usage",
                    limit=1000, cursor=cursor)
        result.extend(page.data)
        cursor = page.meta.cursor
        if not cursor or not page.data:
            return result


def in_reasoning_node(observation, by_id):
    """True if an ancestor of the observation is one of REASONING_NODES.

    If the chain of parents is broken (e.g. spans lost through an export failure), the call is
    treated as a default call; such items are marked as incomplete anyway.
    """
    parent, steps = observation.parent_observation_id, 0
    while parent in by_id and steps < 200:
        node = by_id[parent]
        if node.name in REASONING_NODES:
            return True
        parent, steps = node.parent_observation_id, steps + 1
    return False


class SampleMapper:
    """Map a Langfuse dataset item ID to the local sample ID."""

    def __init__(self, api):
        self.api = api
        self.cache = {}

    def __call__(self, dataset_item_id, dataset_name, sample_ids):
        # CR-LT-KGQA items use the sample ID itself as item ID; GTSQA and GTSQA-UA items use
        # "<dataset name>-<sample ID>" (Evaluation/prepare_dataset.py).
        if dataset_item_id in sample_ids:
            return dataset_item_id, "sample ID"
        prefix = f"{dataset_name}-"
        if dataset_item_id.startswith(prefix):
            return dataset_item_id[len(prefix):], "prefixed ID"
        if dataset_item_id not in self.cache:
            item = call(self.api.dataset_items.get, id=dataset_item_id)
            metadata = item.metadata if isinstance(item.metadata, dict) else {}
            self.cache[dataset_item_id] = None if metadata.get("sample_id") is None else str(metadata["sample_id"])
        return self.cache[dataset_item_id], "metadata"


# ======================================================================
# Local information
# ======================================================================


def langfuse_dataset_name(dataset, split):
    with (SPLIT_DIR / DATASETS[dataset]["manifest"]).open(encoding="utf-8") as file:
        return json.load(file)["splits"][split]["langfuse_dataset"]


def from_time(record):
    """Lower time bound for the Experiments API: one day before the local start of the run."""
    started = dt.datetime.strptime(record["run"]["started_at"], "%Y-%m-%d %H:%M:%S")
    return (started - dt.timedelta(days=1)).replace(tzinfo=dt.timezone.utc)


def export_failure_flags(log_path):
    """Return the sample IDs whose spans may have been lost through 'Failed to export span batch'."""
    flagged, order, start = set(), [], {}
    current = None
    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        started = STARTED.search(line)
        if started:
            current = started.group(1)
            order.append(current)
            continue
        stamp = LOG_TIME.match(line)
        if not stamp or current is None:
            continue
        moment = dt.datetime.strptime(stamp.group(1), "%Y-%m-%d %H:%M:%S")
        if "Setting LLM" in line and current not in start:
            start[current] = moment
        elif "Failed to export span batch" in line:
            flagged.add(current)
            position = order.index(current)
            if position > 0 and current in start and (moment - start[current]).total_seconds() < PREVIOUS_ITEM_WINDOW_S:
                flagged.add(order[position - 1])
    return flagged


# ======================================================================
# Extraction
# ======================================================================


def extract_run(api, mapper, entry, split, manifest_ids, diagnostics):
    notes = []
    loaded = load_run(entry, split, manifest_ids, notes)
    dataset_name = langfuse_dataset_name(entry["dataset"], split)
    sources = [(loaded["path"], loaded["record"])]
    for prefix in entry["reruns"]:
        path = find_record(split, prefix)
        with path.open(encoding="utf-8") as file:
            sources.append((path, json.load(file)))

    traces, report = {}, {"run": f"{entry['system']} {entry['model']} {entry['dataset']} {entry['label']}",
                           "notes": notes, "sources": []}
    for path, record in sources:
        experiment_id = record["run"]["dataset_run_id"]
        start = from_time(record)
        found = [e for e in call(api.experiments.list, from_start_time=start, id=experiment_id, limit=10).data
                 if e.id == experiment_id]
        returned = experiment_items(api, experiment_id, start)
        # The API filter on the experiment ID is not always applied (observed for a run created shortly
        # before the extraction): keep only the items that belong to this experiment.
        items = [item for item in returned if item.experiment_id == experiment_id]
        foreign = len(returned) - len(items)
        mapped, via, duplicates, unmapped = {}, Counter(), [], []
        for item in items:
            sample_id, how = mapper(item.experiment_item_id, dataset_name, set(manifest_ids))
            if sample_id is None:
                unmapped.append(item.experiment_item_id)
                continue
            via[how] += 1
            if sample_id in mapped:
                duplicates.append(sample_id)
            mapped[sample_id] = item
        report["sources"].append({
            "record": path.name, "experiment_id": experiment_id,
            "experiments_found": [(e.id, e.name) for e in found], "run_name": record["run"].get("run_name"),
            "items": len(items), "foreign_items_dropped": foreign,
            "mapped_via": dict(via), "duplicates": duplicates, "unmapped": unmapped,
            "export_flags": sorted(export_failure_flags(path.with_suffix(".log"))),
        })
        for sample_id, item in mapped.items():
            traces.setdefault(path.name, {})[sample_id] = item

    flags = {path.name: set(src["export_flags"]) for (path, _), src in zip(sources, report["sources"])}
    record_limits = {path.name: record["run"]["agent_config"].get("reasoning_max_tokens", 3000)
                     for path, record in sources}
    rows = []
    for sample_id, local in sorted(loaded["items"].items()):
        source = sources[0][0].name
        if sample_id in loaded["reruns"]:
            source = next(p.name for p, r in sources[1:] if any(str(i["sample_id"]) == sample_id for i in r["items"]))
        item = traces.get(source, {}).get(sample_id)
        row = {"system": entry["system"], "model": entry["model"], "dataset": entry["dataset"],
               "run": entry["label"], "sample_id": sample_id, "source_record": source,
               "execution_failed": local["execution_status"] != "completed", "steps": local.get("steps"),
               "export_failure_flag": sample_id in flags.get(source, set()), "trace_found": item is not None}
        if item is not None:
            obs = observations(api, item.trace_id)
            generations = [o for o in obs if o.type == "GENERATION"]
            reasoning_limit = record_limits[source]
            at_limit = at_limit_reasoning = 0
            by_id = {x.id: x for x in obs}
            for o in generations:
                in_reasoning = in_reasoning_node(o, by_id)
                limit = reasoning_limit if in_reasoning else DEFAULT_OUTPUT_LIMIT
                if output_tokens(o.usage_details) >= limit:
                    at_limit += 1
                    at_limit_reasoning += in_reasoning
            usage_keys = Counter(k for o in generations for k in (o.usage_details or {}))
            diagnostics["usage_total_mismatch"] += sum(not usage_matches_total(o.usage_details)
                                                       for o in generations)
            row.update({
                "trace_id": item.trace_id,
                "observations": len(obs),
                "llm_calls": len(generations),
                "input_tokens": sum(input_tokens(o.usage_details) for o in generations),
                "output_tokens": sum(output_tokens(o.usage_details) for o in generations),
                "max_call_output_tokens": max((output_tokens(o.usage_details) for o in generations),
                                              default=0),
                "calls_at_limit": at_limit,
                "calls_at_limit_reasoning": at_limit_reasoning,
                "item_latency_s": (item.end_time - item.start_time).total_seconds() if item.end_time else None,
            })
            diagnostics["usage_keys"].update(usage_keys)
            diagnostics["generation_names"][entry["system"]].update(o.name for o in generations)
            diagnostics["span_names"][entry["system"]].update(o.name for o in obs if o.type != "GENERATION")
            starts = [o.start_time for o in obs if o.start_time is not None]
            ends = [o.end_time for o in obs if o.end_time is not None]
            if starts and ends:
                row["observations_span_s"] = (max(ends) - min(starts)).total_seconds()
        rows.append(row)
    return rows, report


# ======================================================================
# Output
# ======================================================================

FIELDS = ["system", "model", "dataset", "run", "sample_id", "source_record", "trace_found", "trace_id",
          "execution_failed", "export_failure_flag", "steps", "observations", "llm_calls", "input_tokens",
          "output_tokens", "item_latency_s", "observations_span_s",
          "max_call_output_tokens", "calls_at_limit", "calls_at_limit_reasoning"]


def write_diagnostics(path, split, reports, rows, diagnostics):
    out = [f"# Cost extraction diagnostics: {split} split", ""]
    out += ["## Runs", "",
            "| run | record | experiment found (id = run id) | items | mapped via | duplicates | unmapped | export-flagged items |",
            "|---|---|---|---|---|---|---|---|"]
    for report in reports:
        for s in report["sources"]:
            found = "; ".join(f"{i} {'(name matches)' if n == s['run_name'] else '(name differs: ' + str(n) + ')'}"
                              for i, n in s["experiments_found"]) or "NOT FOUND"
            items_cell = str(s["items"]) + (f" ({s['foreign_items_dropped']} of other experiments dropped)"
                                            if s["foreign_items_dropped"] else "")
            out.append(f"| {report['run']} | {s['record']} | {found} | {items_cell} | {s['mapped_via']} | "
                       f"{s['duplicates'] or ''} | {s['unmapped'] or ''} | {' '.join(s['export_flags'])} |")
        for note in report["notes"]:
            out.append(f"\nNote: {note}")
    out += ["", "## Usage keys of GENERATION observations", "", json.dumps(dict(diagnostics["usage_keys"])), "",
            "Input tokens = sum of input and input_* keys; output tokens = sum of output and output_* keys "
            "(reasoning included). Calls whose parts do not add up to the reported total: "
            f"{diagnostics['usage_total_mismatch']}.", ""]
    for kind in ("generation_names", "span_names"):
        out += [f"## Names of {kind.replace('_names', '')} observations by system", ""]
        for system, names in diagnostics[kind].items():
            out.append(f"- {system}: {json.dumps(dict(names.most_common(25)))}")
        out.append("")

    out += ["## LLM calls versus local steps (complete items only)", "",
            "Items without execution failure, with a trace and without an export-failure flag.", ""]
    pairs = defaultdict(Counter)
    for r in rows:
        if r["trace_found"] and not r["execution_failed"] and not r["export_failure_flag"]:
            pairs[(r["system"], r["dataset"])][(r["steps"], r["llm_calls"])] += 1
    for (system, dataset), counter in sorted(pairs.items()):
        listing = ", ".join(f"steps={s} calls={c}: {n}" for (s, c), n in sorted(counter.items(), key=str))
        out.append(f"- {system} {dataset}: {listing}")
    out.append("")

    out += ["## Calls at the output limit", "",
            "A call reached its limit if its output tokens (reasoning included) were >= the limit: "
            "reasoning_max_tokens inside the reasoning and generate_answer nodes, "
            f"{DEFAULT_OUTPUT_LIMIT} elsewhere. Items without a trace are not included.", "",
            "| run | items with trace | LLM calls | calls at limit | of which reasoning/answer | "
            "items with a call at limit | of which execution failures | max output tokens of a call |",
            "|---|---|---|---|---|---|---|---|"]
    grouped = defaultdict(list)
    for r in rows:
        if r["trace_found"]:
            grouped[(r["system"], r["model"], r["dataset"], r["run"])].append(r)
    for key, group in grouped.items():
        hit = [r for r in group if r["calls_at_limit"] > 0]
        out.append(f"| {' '.join(key)} | {len(group)} | {sum(r['llm_calls'] for r in group)} | "
                   f"{sum(r['calls_at_limit'] for r in group)} | {sum(r['calls_at_limit_reasoning'] for r in group)} | "
                   f"{len(hit)} | {sum(r['execution_failed'] for r in hit)} | "
                   f"{max(r['max_call_output_tokens'] for r in group)} |")
    out.append("")

    compared = [r for r in rows if r.get("observations_span_s") is not None and r.get("item_latency_s") is not None]
    out += ["## Run time: experiment item (end - start) versus span of the trace's observations", ""]
    if compared:
        diffs = [r["item_latency_s"] - r["observations_span_s"] for r in compared]
        out.append(f"{len(compared)} items compared; difference min {min(diffs):.2f} s, max {max(diffs):.2f} s, "
                   f"mean {sum(diffs) / len(diffs):.2f} s.")
    else:
        out.append("No items compared.")
    out.append("")
    path.write_text("\n".join(out), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Extract per-item cost data from Langfuse (read-only).")
    parser.add_argument("--split", choices=sorted(REGISTRY), required=True)
    args = parser.parse_args()

    if not ENV_FILE.is_file():
        sys.exit(f"Environment file not found: {ENV_FILE}")
    load_dotenv(ENV_FILE, override=True)
    from langfuse import Langfuse  # imported after the environment is loaded
    api = Langfuse().api
    mapper = SampleMapper(api)

    manifests = {dataset: load_manifest_ids(dataset, args.split) for dataset in DATASETS}
    diagnostics = {"usage_keys": Counter(), "usage_total_mismatch": 0, "generation_names": defaultdict(Counter),
                   "span_names": defaultdict(Counter)}
    all_rows, reports = [], []
    try:
        for entry in REGISTRY[args.split]:
            if entry["file"] is None:
                continue
            print(f"{entry['system']} {entry['model']} {entry['dataset']} {entry['label']} ...", flush=True)
            rows, report = extract_run(api, mapper, entry, args.split, manifests[entry["dataset"]], diagnostics)
            all_rows.extend(rows)
            reports.append(report)
            missing = sum(not r["trace_found"] for r in rows)
            print(f"  {len(rows)} items, {missing} without trace", flush=True)
    except AnalysisError as error:
        sys.exit(f"Stopped, no output written: {error}")

    out_dir = OUTPUT_DIR / args.split
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "costs_items.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_rows)
    write_diagnostics(out_dir / "diagnostics.md", args.split, reports, all_rows, diagnostics)
    print(f"Outputs written to {out_dir.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
