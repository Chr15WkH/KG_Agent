"""
Main analysis of the evaluation runs, following Evaluation/ANALYSIS_PLAN.md (all sections except cost).

Reads only local files: the run records in results/experiments/<split>/, the split manifests in
Dataset/splits/ and the GTSQA gold file (graph structure types). Nothing is sent to Langfuse.

Every run regenerates all outputs of the chosen split in results/analysis/<split>/ from the run
registry below. Runs and comparisons that the plan requires but that have no data yet appear as
"pending" rows, so that missing analyses stay visible. Outputs are written only after all checks
have passed.

Usage (from the project root):
    python Evaluation/analysis/analyze_results.py --split development
    python Evaluation/analysis/analyze_results.py --split test
"""

import argparse
import csv
import json
import math
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXPERIMENTS_DIR = PROJECT_ROOT / "results" / "experiments"
OUTPUT_DIR = PROJECT_ROOT / "results" / "analysis"
SPLIT_DIR = PROJECT_ROOT / "Dataset" / "splits"
ALPHA = 0.05

# ======================================================================
# Systems, models and datasets
# ======================================================================

# System label -> (agent_version in the run record, expected known_entities_hint or None if irrelevant)
SYSTEMS = {
    "v1": ("ark_v1", None),
    "v1.1": ("ark_v1_1", None),
    "v2-h1d0": ("ark_v2", True),
    "v2-h0d0": ("ark_v2", False),
}

M27 = "qwen3.8:27b"
M9 = "qwen3.5:9b"
M_CLOUD = "cloud model (to be selected)"

DATASETS = {
    "gtsqa": {"manifest": "gtsqa_splits.json", "label": "GTSQA"},
    "gtsqa_ua": {"manifest": "gtsqa_ua_splits.json", "label": "GTSQA-UA"},
    "crlt": {"manifest": "crlt_splits.json", "label": "CR-LT-KGQA"},
}

# Metric -> (dataset, test). Entity EM, Boolean EM and Decision Accuracy are binary per item.
METRICS = {
    "entity_em": ("gtsqa", "McNemar"),
    "gec": ("gtsqa", "sign test"),
    "boolean_em": ("crlt", "McNemar"),
    "decision_accuracy": ("gtsqa_ua", "McNemar"),
}

# The four structures with four edges form the main analysis group (Chapter 3).
MAIN_GROUP = {"(4)", "(3)(1)", "(2)(2)", "((2)(1))", "(2(1)(1))", "((1)(1))(1)"}

# Substrings of error_message that mark an LLM service error, i.e. an error unrelated to the agent.
# Timeouts after the automatic retries count as execution failures of the agent (Chapter 3).
INFRA_PATTERNS = ("Connection error", "APIConnectionError", "ServiceUnavailable", "InternalServerError")

# Run labels per split. On the development set, both repetitions used seed 42; they take the place of
# the two seeds so that the decision rule for primary comparisons can be tested.
LABELS = {"development": ("rep1", "rep2"), "test": ("seed42", "seed43")}
EXPECTED_SEED = {"rep1": 42, "rep2": 42, "seed42": 42, "seed43": 43}


# ======================================================================
# Run registry
# ======================================================================
# file: timestamp prefix of the run record (None = run not available yet).
# reruns: timestamp prefixes of manual reruns of items that failed because of LLM service errors.


def run(system, model, dataset, label, file=None, reruns=()):
    return {"system": system, "model": model, "dataset": dataset, "label": label,
            "file": file, "reruns": tuple(reruns)}


def pending_other_models():
    """Runs for S3 that are planned but not yet available (seed 42 only)."""
    return [run(system, model, dataset, "seed42")
            for model in (M9, M_CLOUD)
            for system in ("v1.1", "v2-h1d0")
            for dataset in ("crlt", "gtsqa", "gtsqa_ua")]


REGISTRY = {
    "development": [
        run("v2-h1d0", M27, "gtsqa_ua", "rep1", "20261129-133853"),
        run("v2-h1d0", M27, "gtsqa_ua", "rep2", "20261129-151933"),
        run("v2-h1d0", M27, "gtsqa", "rep1", "20261129-201414"),
        run("v2-h1d0", M27, "gtsqa", "rep2", "20261129-220308"),
        run("v2-h1d0", M27, "crlt", "rep1", "20261129-233643"),
        run("v2-h1d0", M27, "crlt", "rep2", "20261130-000015"),
        run("v2-h0d0", M27, "crlt", "rep1", "20261130-093303"),
        run("v2-h0d0", M27, "crlt", "rep2", "20261130-095317"),
        run("v2-h0d0", M27, "gtsqa", "rep1", "20261130-101327"),
        run("v2-h0d0", M27, "gtsqa", "rep2", "20261130-120736"),
        run("v2-h0d0", M27, "gtsqa_ua", "rep1", "20261130-125747"),
        run("v2-h0d0", M27, "gtsqa_ua", "rep2", "20261130-133825"),
        run("v1", M27, "crlt", "rep1", "20261201-155601"),
        run("v1", M27, "crlt", "rep2", "20261201-161030"),
        run("v1.1", M27, "crlt", "rep1", "20261202-094411"),
        run("v1.1", M27, "crlt", "rep2", "20261202-100058"),
        run("v1.1", M27, "gtsqa", "rep1", "20261202-101735"),
        run("v1.1", M27, "gtsqa", "rep2", "20261202-121350"),
        run("v1.1", M27, "gtsqa_ua", "rep1", "20261202-124648"),
        run("v1.1", M27, "gtsqa_ua", "rep2", "20261202-131208"),
    ],
    "test": [
        # qwen3.8:27b, seed 42
        run("v2-h1d0", M27, "crlt", "seed42", "20261202-174626"),
        run("v2-h1d0", M27, "gtsqa", "seed42", "20261203-144950", reruns=["20261206-142504"]),
        run("v2-h1d0", M27, "gtsqa_ua", "seed42", "20261203-174825"),
        run("v1", M27, "crlt", "seed42", "20261203-203143"),
        run("v1.1", M27, "crlt", "seed42", "20261203-211651", reruns=["20261206-143119"]),
        run("v1.1", M27, "gtsqa", "seed42", "20261203-222030"),
        run("v1.1", M27, "gtsqa_ua", "seed42", "20261204-194114"),
        run("v2-h0d0", M27, "crlt", "seed42", "20261204-211029"),
        run("v2-h0d0", M27, "gtsqa", "seed42", "20261204-221331"),
        run("v2-h0d0", M27, "gtsqa_ua", "seed42", "20261205-103623"),
        # qwen3.8:27b, seed 43 (primary comparisons only)
        run("v2-h1d0", M27, "gtsqa", "seed43", "20261205-154904"),
        run("v2-h1d0", M27, "gtsqa_ua", "seed43", "20261205-190326"),
        run("v1.1", M27, "gtsqa", "seed43", "20261205-215912", reruns=["20261206-143417"]),
        run("v1.1", M27, "gtsqa_ua", "seed43", "20261206-113951"),
        # qwen3.5:9b and the cloud model (S3)
        *pending_other_models(),
    ],
}


# ======================================================================
# Comparisons (ANALYSIS_PLAN.md, Section 2)
# ======================================================================


def comparison_specs(labels):
    first = labels[0]
    specs = []

    def add(cid, category, model, metric, a, b, run_labels):
        specs.append({"id": cid, "category": category, "model": model, "metric": metric,
                      "dataset": METRICS[metric][0], "test": METRICS[metric][1],
                      "a": a, "b": b, "labels": list(run_labels)})

    add("P1", "primary", M27, "entity_em", "v2-h1d0", "v1.1", labels)
    add("P2", "primary", M27, "gec", "v2-h1d0", "v1.1", labels)
    add("P3", "primary", M27, "decision_accuracy", "v2-h1d0", "v1.1", labels)
    for metric in ("entity_em", "gec", "decision_accuracy", "boolean_em"):
        add("S1", "secondary", M27, metric, "v2-h1d0", "v2-h0d0", [first])
    add("S2", "secondary", M27, "boolean_em", "v2-h1d0", "v1.1", [first])
    for model in (M9, M_CLOUD):
        for metric in ("entity_em", "gec", "decision_accuracy", "boolean_em"):
            add("S3", "secondary", model, metric, "v2-h1d0", "v1.1", [first])
    add("C1", "consistency", M27, "boolean_em", "v1.1", "v1", [first])
    return specs


# ======================================================================
# Loading and checks
# ======================================================================


class AnalysisError(Exception):
    pass


def find_record(split, prefix):
    matches = sorted((EXPERIMENTS_DIR / split).glob(f"{prefix}_*.json"))
    if len(matches) != 1:
        raise AnalysisError(f"Expected exactly one run record for {prefix} in {split}, found {len(matches)}.")
    return matches[0]


def load_manifest_ids(dataset, split):
    with (SPLIT_DIR / DATASETS[dataset]["manifest"]).open(encoding="utf-8") as file:
        manifest = json.load(file)
    return [str(sample_id) for sample_id in manifest["splits"][split]["sample_ids"]]


def failure_class(item):
    if item["execution_status"] == "completed":
        return None
    message = item.get("error_message") or ""
    return "infrastructure" if any(pattern in message for pattern in INFRA_PATTERNS) else "agent"


def check_record(record, entry, split, path):
    info = record["run"]
    agent_version, hint = SYSTEMS[entry["system"]]
    config = info["agent_config"]
    problems = []
    if info["agent_version"] != agent_version:
        problems.append(f"agent_version {info['agent_version']!r}, expected {agent_version!r}")
    if info["dataset_type"] != entry["dataset"]:
        problems.append(f"dataset_type {info['dataset_type']!r}, expected {entry['dataset']!r}")
    if info["split"] != split:
        problems.append(f"split {info['split']!r}, expected {split!r}")
    if config["llm"]["model"] != entry["model"]:
        problems.append(f"model {config['llm']['model']!r}, expected {entry['model']!r}")
    if config["llm"]["seed"] != EXPECTED_SEED[entry["label"]]:
        problems.append(f"seed {config['llm']['seed']}, expected {EXPECTED_SEED[entry['label']]}")
    if hint is not None and config["known_entities_hint"] != hint:
        problems.append(f"known_entities_hint {config['known_entities_hint']}, expected {hint}")
    if problems:
        raise AnalysisError(f"{path.name}: " + "; ".join(problems))


def load_run(entry, split, manifest_ids, notes):
    """Load one run, apply its reruns and return the merged items with bookkeeping."""
    path = find_record(split, entry["file"])
    with path.open(encoding="utf-8") as file:
        record = json.load(file)
    check_record(record, entry, split, path)

    items = {}
    for item in record["items"]:
        sample_id = str(item["sample_id"])
        if sample_id in items:
            raise AnalysisError(f"{path.name}: duplicate sample {sample_id}.")
        items[sample_id] = item
    if set(items) != set(manifest_ids):
        missing = sorted(set(manifest_ids) - set(items))
        extra = sorted(set(items) - set(manifest_ids))
        raise AnalysisError(f"{path.name}: items differ from the split manifest (missing {missing}, extra {extra}).")
    original = dict(items)

    rerun_ids = []
    for prefix in entry["reruns"]:
        rerun_path = find_record(split, prefix)
        with rerun_path.open(encoding="utf-8") as file:
            rerun_record = json.load(file)
        for key in ("agent_version", "dataset_type", "split", "agent_config"):
            if rerun_record["run"][key] != record["run"][key]:
                raise AnalysisError(f"{rerun_path.name}: {key} differs from the original run {path.name}.")
        for item in rerun_record["items"]:
            sample_id = str(item["sample_id"])
            if sample_id not in items:
                raise AnalysisError(f"{rerun_path.name}: sample {sample_id} is not in {path.name}.")
            if failure_class(original[sample_id]) != "infrastructure":
                raise AnalysisError(f"{rerun_path.name}: sample {sample_id} did not fail because of an LLM service error.")
            if sample_id in rerun_ids:
                raise AnalysisError(f"Sample {sample_id} of {path.name} is rerun more than once.")
            items[sample_id] = item
            rerun_ids.append(sample_id)

    unresolved = sorted(sid for sid, item in items.items()
                        if failure_class(item) == "infrastructure" and sid not in rerun_ids)
    if unresolved:
        message = f"{path.name}: LLM service errors without a rerun: {unresolved}"
        if split == "test":
            raise AnalysisError(message)
        notes.append(message + " (counted as execution failures on the development set).")
    failed_again = sorted(sid for sid in rerun_ids if failure_class(items[sid]) is not None)

    return {"entry": entry, "path": path, "record": record, "original": original, "items": items,
            "reruns": rerun_ids, "failed_again": failed_again, "unresolved": unresolved}


# ======================================================================
# Per-item outcomes and metrics
# ======================================================================


def outcome(sample_id, item, dataset, source):
    failed = item["execution_status"] != "completed"
    scores = item.get("scores") or {}

    def score(key):
        if failed:
            return 0.0
        value = scores.get(key)
        if value is None:
            raise AnalysisError(f"{source}: sample {sample_id} is completed but has no score {key!r}.")
        return float(value)

    result = {
        "failed": failed,
        "abstained": (not failed) and item.get("answer_status") == "abstained",
        "answered": (not failed) and item.get("answer_status") == "answered",
        "termination_reason": item.get("termination_reason") if not failed else "execution_failure",
    }
    if dataset == "gtsqa":
        result["entity_em"] = score("entity_exact_match")
        result["gec"] = score("graph_evidence_coverage")
    elif dataset == "crlt":
        result["boolean_em"] = score("boolean_exact_match")
    else:
        result["decision_accuracy"] = score("refusal_decision_correct")
        result["answerable"] = sample_id.endswith("-original")
    return result


def outcomes_of(items, dataset, source):
    return {sid: outcome(sid, item, dataset, source) for sid, item in items.items()}


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else float("nan")


def compute_metrics(outcomes, dataset):
    rows = list(outcomes.values())
    n = len(rows)
    metrics = {
        "planned": n,
        "execution_failures": sum(r["failed"] for r in rows),
        "abstained": sum(r["abstained"] for r in rows),
    }
    metrics["execution_failure_rate"] = metrics["execution_failures"] / n
    metrics["refusal_rate"] = metrics["abstained"] / n
    if dataset == "gtsqa":
        metrics["entity_em"] = mean(r["entity_em"] for r in rows)
        metrics["gec"] = mean(r["gec"] for r in rows)
        metrics["complete_evidence_rate"] = mean(1.0 if r["gec"] == 1.0 else 0.0 for r in rows)
    elif dataset == "crlt":
        metrics["boolean_em"] = mean(r["boolean_em"] for r in rows)
    else:
        answerable = [r for r in rows if r["answerable"]]
        unanswerable = [r for r in rows if not r["answerable"]]
        metrics["decision_accuracy"] = mean(r["decision_accuracy"] for r in rows)
        metrics["hallucination_rate"] = sum(r["answered"] for r in unanswerable) / len(unanswerable)
        metrics["false_refusal_rate"] = sum(r["abstained"] for r in answerable) / len(answerable)
    return metrics


# Run-record summary keys used to cross-check the recomputed metrics of the original items.
SUMMARY_KEYS = {
    "gtsqa": {"entity_em": "end_to_end_accuracy", "gec": "mean_graph_evidence_coverage"},
    "crlt": {"boolean_em": "end_to_end_accuracy"},
    "gtsqa_ua": {"decision_accuracy": "answerability_accuracy", "hallucination_rate": "hallucination_rate",
                 "false_refusal_rate": "false_refusal_rate"},
}


def cross_check(loaded):
    dataset = loaded["entry"]["dataset"]
    summary = loaded["record"].get("summary", {})
    recomputed = compute_metrics(outcomes_of(loaded["original"], dataset, loaded["path"].name), dataset)
    for metric, key in SUMMARY_KEYS[dataset].items():
        if key not in summary:
            raise AnalysisError(f"{loaded['path'].name}: summary has no {key!r}.")
        if abs(summary[key] - recomputed[metric]) > 1e-9:
            raise AnalysisError(f"{loaded['path'].name}: recomputed {metric} = {recomputed[metric]:.6f}, "
                                f"summary {key} = {summary[key]:.6f}.")


# ======================================================================
# Tests
# ======================================================================


def binomial_two_sided(b, c):
    """Exact two-sided p-value of b against c under a fair coin (McNemar test and sign test)."""
    m = b + c
    if m == 0:
        return 1.0
    tail = sum(math.comb(m, k) for k in range(min(b, c) + 1))
    return min(1.0, 2 * tail / 2 ** m)


def paired_test(outcomes_a, outcomes_b, metric, context):
    if set(outcomes_a) != set(outcomes_b):
        raise AnalysisError(f"{context}: the two runs do not cover the same items.")
    ids = sorted(outcomes_a)
    values_a = [outcomes_a[i][metric] for i in ids]
    values_b = [outcomes_b[i][metric] for i in ids]
    if METRICS[metric][1] == "McNemar":
        if any(v not in (0.0, 1.0) for v in values_a + values_b):
            raise AnalysisError(f"{context}: {metric} is not binary.")
    b = sum(1 for x, y in zip(values_a, values_b) if x > y)
    c = sum(1 for x, y in zip(values_a, values_b) if x < y)
    return {"n": len(ids), "mean_a": mean(values_a), "mean_b": mean(values_b),
            "diff": mean(values_a) - mean(values_b), "b": b, "c": c, "p": binomial_two_sided(b, c)}


def direction(result):
    return "A better" if result["b"] > result["c"] else "B better"


def run_comparisons(specs, runs):
    rows = []
    for spec in specs:
        base = {"comparison": spec["id"], "category": spec["category"], "model": spec["model"],
                "dataset": DATASETS[spec["dataset"]]["label"], "metric": spec["metric"], "test": spec["test"],
                "system_a": spec["a"], "system_b": spec["b"]}
        results = {}
        for label in spec["labels"]:
            run_a = runs.get((spec["a"], spec["model"], spec["dataset"], label))
            run_b = runs.get((spec["b"], spec["model"], spec["dataset"], label))
            missing = [f"{system} {label}" for system, r in ((spec["a"], run_a), (spec["b"], run_b)) if r is None]
            if missing:
                rows.append({**base, "run": label, "status": "pending: no run registered for " + ", ".join(missing)})
                continue
            context = f"{spec['id']} {spec['metric']} {label}"
            result = paired_test(run_a["outcomes"], run_b["outcomes"], spec["metric"], context)
            results[label] = result
            significant = result["p"] < ALPHA
            if spec["category"] == "consistency":
                passed = result["mean_a"] >= result["mean_b"] and not (significant and result["c"] > result["b"])
                decision = "criterion met" if passed else "criterion not met"
            elif spec["category"] == "primary":
                decision = ""
            else:
                decision = f"significant: {direction(result)}" if significant else "not significant"
                decision += " (single run)"
            rows.append({**base, "run": label, "status": "ok", "n": result["n"],
                         "mean_a": result["mean_a"], "mean_b": result["mean_b"], "diff": result["diff"],
                         "b": result["b"], "c": result["c"], "p_value": result["p"],
                         "p_below_alpha": significant, "decision": decision})
        if spec["category"] == "primary":
            rows.append({**base, "run": "both runs", **primary_decision(spec, results)})
    return rows


def primary_decision(spec, results):
    if not results:
        return {"status": "pending", "decision": "pending"}
    if len(results) < len(spec["labels"]):
        return {"status": "incomplete", "decision": "incomplete: only one run"}
    values = list(results.values())
    summary = {"status": "ok", "n": values[0]["n"],
               "mean_a": mean(r["mean_a"] for r in values), "mean_b": mean(r["mean_b"] for r in values)}
    summary["diff"] = summary["mean_a"] - summary["mean_b"]
    all_significant = all(r["p"] < ALPHA for r in values)
    directions = {direction(r) for r in values}
    if all_significant and len(directions) == 1:
        summary["decision"] = f"significant: {directions.pop()} (both runs)"
    elif all_significant:
        summary["decision"] = "not significant: significant in opposite directions"
    else:
        summary["decision"] = "not significant: not significant in both runs"
    return summary


# ======================================================================
# Exploratory analyses
# ======================================================================


def find_key(obj, key):
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for value in obj.values():
            found = find_key(value, key)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for value in obj:
            found = find_key(value, key)
            if found is not None:
                return found
    return None


def load_structures(split):
    path = PROJECT_ROOT / "Dataset" / f"gtsqa_{split}_gold.json"
    with path.open(encoding="utf-8") as file:
        gold = json.load(file)
    structures = {}
    for question in gold["questions"]:
        structure = find_key(question, "graph_isomorphism")
        if structure is None:
            raise AnalysisError(f"{path.name}: question {question.get('id')} has no graph_isomorphism.")
        structures[str(question["id"])] = structure
    return structures


def run_id(r):
    entry = r["entry"]
    return {"system": entry["system"], "model": entry["model"],
            "dataset": DATASETS[entry["dataset"]]["label"], "run": entry["label"]}


def by_structure(runs, structures):
    rows = []
    for r in runs.values():
        if r["entry"]["dataset"] != "gtsqa":
            continue
        groups = {}
        for sid, o in r["outcomes"].items():
            groups.setdefault(structures[sid], []).append(o)
        for structure in sorted(groups, key=lambda s: (s not in MAIN_GROUP, s)):
            members = groups[structure]
            rows.append({**run_id(r), "structure": structure,
                         "group": "main" if structure in MAIN_GROUP else "reference", "n": len(members),
                         "entity_em": mean(o["entity_em"] for o in members),
                         "gec": mean(o["gec"] for o in members),
                         "complete_evidence_rate": mean(1.0 if o["gec"] == 1.0 else 0.0 for o in members)})
    return rows


def ua_by_type(runs):
    rows = []
    for r in runs.values():
        if r["entry"]["dataset"] != "gtsqa_ua":
            continue
        for answerable, name in ((True, "original (answerable)"), (False, "variant (unanswerable)")):
            members = [o for o in r["outcomes"].values() if o["answerable"] == answerable]
            rows.append({**run_id(r), "type": name, "n": len(members),
                         "decision_accuracy": mean(o["decision_accuracy"] for o in members),
                         "answered": sum(o["answered"] for o in members),
                         "abstained": sum(o["abstained"] for o in members),
                         "execution_failures": sum(o["failed"] for o in members)})
    return rows


def termination_reasons(runs):
    rows = []
    for r in runs.values():
        counts = {}
        for o in r["outcomes"].values():
            entry = counts.setdefault(o["termination_reason"] or "unknown", [0, 0])
            entry[0] += 1
            entry[1] += o["abstained"]
        for reason in sorted(counts):
            rows.append({**run_id(r), "termination_reason": reason, "count": counts[reason][0],
                         "of_which_abstained": counts[reason][1]})
    return rows


def with_means(rows, labels, group_fields, numeric_fields, fill_missing=False):
    """Insert a row with run = "mean" after the rows of each configuration that has every run label.

    A configuration is (system, model, dataset); group_fields subdivide it (e.g. structure type).
    With fill_missing, a group absent from one run counts as 0 there (used for counts of
    termination reasons); otherwise every group must be present in every run.
    """
    def config(row):
        return (row["system"], row["model"], row["dataset"])

    present = {}
    for row in rows:
        if row.get("status", "ok") == "ok":
            present.setdefault(config(row), set()).add(row["run"])
    complete = {c for c, runs in present.items() if set(labels) <= runs}
    last_index = {config(row): i for i, row in enumerate(rows)}

    def mean_rows(cfg):
        members = [r for r in rows if config(r) == cfg and r["run"] in labels and r.get("status", "ok") == "ok"]
        keys = []
        for r in members:
            key = tuple(r[f] for f in group_fields)
            if key not in keys:
                keys.append(key)
        result = []
        for key in keys:
            by_label = {r["run"]: r for r in members if tuple(r[f] for f in group_fields) == key}
            if len(by_label) < len(labels) and not fill_missing:
                raise AnalysisError(f"{cfg} {key}: missing in some runs, cannot average.")
            row = {"system": cfg[0], "model": cfg[1], "dataset": cfg[2], "run": "mean", "status": "ok",
                   **dict(zip(group_fields, key))}
            for field in numeric_fields:
                values = [by_label[label].get(field) if label in by_label else 0 for label in labels]
                if any(v in (None, "") for v in values):
                    continue
                row[field] = mean(float(v) for v in values)
            result.append(row)
        return result

    out = []
    for i, row in enumerate(rows):
        out.append(row)
        cfg = config(row)
        if i == last_index[cfg] and cfg in complete:
            out.extend(mean_rows(cfg))
    return out


# ======================================================================
# Output
# ======================================================================


def fmt(value):
    if isinstance(value, float):
        return f"{value:.6g}" if (value != 0 and abs(value) < 1e-3) else f"{value:.4f}"
    return value


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: fmt(row.get(key, "")) for key in fields})


def pct(value):
    return "" if value in ("", None) else f"{100 * value:.1f}"


def num(value):
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else f"{value:.1f}"
    return value


def md_table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return "\n".join(lines)


def p_text(row):
    return "" if "p_value" not in row else f"{row['p_value']:.3g}"


def write_summary(path, split, inventory, metric_rows, comparison_rows, notes):
    out = [f"# Analysis summary: {split} split", "",
           "Generated by `Evaluation/analysis/analyze_results.py` from its run registry; do not edit by hand.",
           "Percentages are shares of all planned items; differences are A minus B in percentage points.", ""]
    out += ["## Notes", ""] + ([f"- {n}" for n in notes] if notes else ["- none"]) + [""]

    out += ["## Run inventory", "", md_table(
        ["system", "model", "dataset", "run", "status", "run record", "reruns", "failed again"],
        [[r["system"], r["model"], r["dataset"], r["run"], r["status"], r.get("file", ""),
          r.get("reruns", ""), r.get("failed_again", "")] for r in inventory]), ""]

    out += ["## Run metrics", ""]
    columns = {
        "GTSQA": [("entity_em", "Entity EM %"), ("gec", "mean GEC %"), ("complete_evidence_rate", "complete evidence %")],
        "GTSQA-UA": [("decision_accuracy", "Decision Accuracy %"), ("hallucination_rate", "HR %"),
                     ("false_refusal_rate", "FRR %")],
        "CR-LT-KGQA": [("boolean_em", "Boolean EM %")],
    }
    for dataset, cols in columns.items():
        rows = [r for r in metric_rows if r["dataset"] == dataset and r["status"] == "ok"]
        if not rows:
            continue
        out += [f"### {dataset}", "", md_table(
            ["system", "model", "run", "n"] + [c[1] for c in cols] + ["refusal %", "exec. failures"],
            [[r["system"], r["model"], r["run"], num(r["planned"])] + [pct(r[c[0]]) for c in cols]
             + [pct(r["refusal_rate"]), num(r["execution_failures"])] for r in rows]), ""]

    for category, title in (("primary", "Primary comparisons"), ("secondary", "Secondary comparisons"),
                            ("consistency", "Consistency check")):
        rows = [r for r in comparison_rows if r["category"] == category]
        out += [f"## {title}", "", md_table(
            ["id", "model", "dataset", "metric", "test", "A", "B", "run", "A %", "B %", "diff (pp)",
             "b", "c", "p", "decision / status"],
            [[r["comparison"], r["model"], r["dataset"], r["metric"], r["test"], r["system_a"], r["system_b"],
              r["run"], pct(r.get("mean_a")), pct(r.get("mean_b")), pct(r.get("diff")), r.get("b", ""),
              r.get("c", ""), p_text(r), r.get("decision") or r["status"]] for r in rows]), ""]

    out += ["## Exploratory analyses", "",
            "See `by_structure.csv`, `ua_by_type.csv` and `termination_reasons.csv`.", ""]
    path.write_text("\n".join(out), encoding="utf-8")


# ======================================================================
# Main
# ======================================================================


def analyse(split):
    notes = []
    manifests = {dataset: load_manifest_ids(dataset, split) for dataset in DATASETS}
    runs, inventory, metric_rows = {}, [], []

    for entry in REGISTRY[split]:
        key = (entry["system"], entry["model"], entry["dataset"], entry["label"])
        if key in runs:
            raise AnalysisError(f"Run registered twice: {key}.")
        base = {"system": entry["system"], "model": entry["model"],
                "dataset": DATASETS[entry["dataset"]]["label"], "run": entry["label"]}
        if entry["file"] is None:
            inventory.append({**base, "status": "pending"})
            metric_rows.append({**base, "status": "pending"})
            continue
        loaded = load_run(entry, split, manifests[entry["dataset"]], notes)
        cross_check(loaded)
        loaded["outcomes"] = outcomes_of(loaded["items"], entry["dataset"], loaded["path"].name)
        runs[key] = loaded
        inventory.append({**base, "status": "ok", "file": loaded["path"].name,
                          "reruns": " ".join(loaded["reruns"]), "failed_again": " ".join(loaded["failed_again"])})
        metrics = compute_metrics(loaded["outcomes"], entry["dataset"])
        metric_rows.append({**base, "status": "ok", "seed": loaded["record"]["run"]["agent_config"]["llm"]["seed"],
                            "run_record": loaded["path"].name, "reruns_applied": len(loaded["reruns"]), **metrics})

    labels = LABELS[split]
    comparison_rows = run_comparisons(comparison_specs(labels), runs)
    structures = load_structures(split)

    # Mean of the two runs for configurations run with both seeds (ANALYSIS_PLAN.md, Section 5.1).
    metric_rows = with_means(metric_rows, labels, [], [
        "planned", "execution_failures", "execution_failure_rate", "abstained", "refusal_rate", "reruns_applied",
        "entity_em", "gec", "complete_evidence_rate", "boolean_em", "decision_accuracy", "hallucination_rate",
        "false_refusal_rate"])
    structure_rows = with_means(by_structure(runs, structures), labels, ["structure", "group"],
                                ["n", "entity_em", "gec", "complete_evidence_rate"])
    ua_rows = with_means(ua_by_type(runs), labels, ["type"],
                         ["n", "decision_accuracy", "answered", "abstained", "execution_failures"])
    termination_rows = with_means(termination_reasons(runs), labels, ["termination_reason"],
                                  ["count", "of_which_abstained"], fill_missing=True)

    out_dir = OUTPUT_DIR / split
    out_dir.mkdir(parents=True, exist_ok=True)
    id_fields = ["system", "model", "dataset", "run"]
    write_csv(out_dir / "run_metrics.csv", metric_rows, id_fields + [
        "status", "seed", "run_record", "reruns_applied", "planned", "execution_failures", "execution_failure_rate",
        "abstained", "refusal_rate", "entity_em", "gec", "complete_evidence_rate", "boolean_em",
        "decision_accuracy", "hallucination_rate", "false_refusal_rate"])
    write_csv(out_dir / "comparisons.csv", comparison_rows, [
        "comparison", "category", "model", "dataset", "metric", "test", "system_a", "system_b", "run", "status",
        "n", "mean_a", "mean_b", "diff", "b", "c", "p_value", "p_below_alpha", "decision"])
    write_csv(out_dir / "by_structure.csv", structure_rows, id_fields + [
        "structure", "group", "n", "entity_em", "gec", "complete_evidence_rate"])
    write_csv(out_dir / "ua_by_type.csv", ua_rows, id_fields + [
        "type", "n", "decision_accuracy", "answered", "abstained", "execution_failures"])
    write_csv(out_dir / "termination_reasons.csv", termination_rows, id_fields + [
        "termination_reason", "count", "of_which_abstained"])
    write_summary(out_dir / "summary.md", split, inventory, metric_rows, comparison_rows, notes)
    return out_dir, notes


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--split", choices=sorted(REGISTRY), required=True)
    args = parser.parse_args()
    try:
        out_dir, notes = analyse(args.split)
    except AnalysisError as error:
        print(f"Analysis stopped, no output written: {error}", file=sys.stderr)
        sys.exit(1)
    for note in notes:
        print(f"Note: {note}")
    print(f"Outputs written to {out_dir.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
