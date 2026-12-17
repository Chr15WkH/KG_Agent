import json
import re
from typing import Optional, Dict, Any, List, Iterable
from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama
from langgraph.graph.state import CompiledStateGraph
from langgraph.graph import StateGraph, START, END
from langchain_core.messages import (
    AnyMessage,
    SystemMessage,
    HumanMessage,
    AIMessage,
    ToolMessage,
)
from langchain_core.runnables import RunnableConfig
from ark_v2.utils import (
    draw_graph,
    get_llm,
    generate_4_digit_hash,
)

from ark_v2.agent import Agent

from ark_v2.data_models.query_models import (
    QueryResultEntitiesExist,
    QueryResultGetEdges,
    QueryResultRelationsExist,
    QueryResultGetTriples,
    QueryResultGetEntities,
)

from ark_v2.graph.graph_interface import (
    GraphInterface,
)

import ark_v2.chat_prompt_templates as prompts
from ark_v2.data_models.agent_models import (
    AgentState,
    QuestionTypes,
    RuntimeState,
    ReasoningStep,
    Anchor,
    AnchorVerified,
    Relation,
    RelationVerified,
    ReasoningStepResult,
    ReasoningStepResultVerified,
    FinalAnswerYesNo,
    FinalAnswerEntityList,
    ConclusionRecord,
    CandidateRecord,
    normalize_entity_name,
    strip_entity_id,
    same_entity,
    get_entity_id,
    KnownEntities,
    KnownEntityChoice,
    RequestDecomposition,
    ConstrainedReasoningStepResult,
)
from ark_v2.data_models.graph_models import NodeVerified

# Exploration Record

def _resolve_entity_name(name: str, known_entities: List[str]) -> str:
    """
    Replace an LLM-written entity name with its graph name, if unambiguous.
    known_entities are graph names the program is sure about in this step.
    Exact match first, otherwise a unique match by same_entity.
    If neither exists, name is returned unchanged.
    """
    target = normalize_entity_name(name)
    for entity in known_entities:
        if normalize_entity_name(entity) == target:
            return entity
    matches = list(dict.fromkeys(e for e in known_entities if same_entity(e, name)))
    return matches[0] if len(matches) == 1 else name


def _resolve_known_entity(result: NodeVerified) -> List[str]:
    """
    Map an entity name written by the LLM to the graph entities it refers to.
    result is the entities_exist result for the name, with alternatives.
    - The name is a graph name: [name].
    - Otherwise the alternatives with the same name (same_entity). If several remain,
      keep those that also match in letter case, if any; otherwise keep all of them.
    Returns [] if no alternative has the same name.
    """
    if result.verified:
        return [result.value]

    matches = []
    for alternative in result.alternatives or []:
        node = alternative["node"]
        if same_entity(node, result.value) and node not in matches:
            matches.append(node)

    if len(matches) > 1:
        same_case = []
        for node in matches:
            if strip_entity_id(node) == strip_entity_id(result.value):
                same_case.append(node)
        if same_case:
            matches = same_case
    return matches


def _find_known_entity(name: str, nodes: Iterable[str]) -> List[str]:
    """
    Find the graph entities that an entity name written by the LLM refers to, by name only.
    nodes are the names of all graph entities.
    - The name is a graph name (including its ID): [name].
    - Otherwise all graph entities whose name without ID equals the name, ignoring letter case
      and extra spaces. If several match, only those that also match in letter case are kept, if any.
    Returns [] if no graph entity has the same name.
    """
    nodes = list(nodes)
    if name in nodes:
        return [name]

    target = normalize_entity_name(name)
    matches = []
    for node in nodes:
        if normalize_entity_name(strip_entity_id(node)) == target:
            matches.append(node)

    if len(matches) > 1:
        written = " ".join(name.split())
        same_case = []
        for node in matches:
            if " ".join(strip_entity_id(node).split()) == written:
                same_case.append(node)
        if same_case:
            matches = same_case
    return matches


def _record_step_conclusions(
    state: RuntimeState, step: ReasoningStep
) -> List[ConclusionRecord]:
    """Verify the conclusions of a valid reasoning step and add them to the exploration record."""
    exploration = state.exploration
    result = step.result.result
    relation = step.relation_selected.candidate
    anchor_name = step.anchor.anchor.value
    query = {
        "anchor": anchor_name,
        "relation": relation.value,
        "direction": relation.direction,
    }
    triples_by_key = step.get_dict_triples_retrieved()
    # Entities at the other end of the retrieved triples. 
    other_end = [
        t.tail.value if relation.direction == "outgoing" else t.head.value
        for t in (step.triples_retrieved or [])
    ]

    records: List[ConclusionRecord] = []
    for conclusion in result.conclusions:
        # Only conclusions of a constrained step have a constraint_id; it is kept as written
        constraint_id = getattr(conclusion, "constraint_id", None)
        record = ConclusionRecord(
            conclusion_id=len(exploration.conclusions) + 1,
            iteration=state.iteration,
            candidate=conclusion.candidate,
            condition=conclusion.condition,
            constraint_id=constraint_id.strip() if constraint_id else None,
            status=conclusion.status,
            evidence_type=conclusion.evidence_type,
            absent_entity=conclusion.absent_entity,
            query=query,
        )

        if conclusion.evidence_type == "kg_triple":
            keys = list(dict.fromkeys(conclusion.keys))
            missing = [k for k in keys if k not in triples_by_key]
            if not keys:
                record.rejection_reason = "kg_triple without keys"
            elif missing:
                record.rejection_reason = f"keys not retrieved in this step: {missing}"
            else:
                cited = [triples_by_key[k] for k in keys]
                cited_entities = [e for t in cited for e in (t.head.value, t.tail.value)]
                # _resolve_entity_name returns a cited entity only for a unique match;
                # with no match or an ambiguous one, it keeps the original name
                resolved = _resolve_entity_name(conclusion.candidate, cited_entities)
                # Resolution succeeded only if the result is one of the cited entities
                if resolved in cited_entities:
                    record.triples = cited
                    record.verified = True
                else:
                    # A unique match would have been resolved above, so any
                    # remaining match means the name fits several cited entities
                    matches = list(dict.fromkeys(
                        e for e in cited_entities if same_entity(e, conclusion.candidate)
                    ))
                    if matches:
                        record.rejection_reason = (
                            "candidate name without ID matches several cited entities: "
                            + "; ".join(matches)
                        )
                    else:
                        record.rejection_reason = (
                            "candidate is not an entity of the cited triples"
                        )

        elif conclusion.evidence_type == "kg_absence":
            if not conclusion.absent_entity:
                record.rejection_reason = "kg_absence without absent_entity"
            else:
                if same_entity(anchor_name, conclusion.candidate):
                    checked = conclusion.absent_entity
                elif same_entity(anchor_name, conclusion.absent_entity):
                    checked = conclusion.candidate
                else:
                    checked = None
                if checked is None:
                    record.rejection_reason = (
                        "anchor of this step is neither the candidate nor the absent entity"
                    )
                elif any(same_entity(checked, entity) for entity in other_end):
                    record.rejection_reason = (
                        f"'{checked}' appears in the retrieved triples"
                    )
                else:
                    record.verified = True
        # background / guess: verified stays False, no rejection_reason

        # Use the graph name of the entity if the program can determine it
        evidence_entities = [anchor_name] + [
            entity for t in record.triples for entity in (t.head.value, t.tail.value)
        ]
        record.candidate = _resolve_entity_name(conclusion.candidate, evidence_entities)

        exploration.conclusions.append(record)
        records.append(record)

        # If no existing candidate matches, add a new one to the candidate list
        candidate = exploration.find_candidate(record.candidate)
        if candidate is None:
            candidate = CandidateRecord(
                name=record.candidate, source_iteration=state.iteration
            )
            exploration.candidates.append(candidate)
        candidate.conclusion_ids.append(record.conclusion_id)
        if record.verified and record.status == "not_satisfied":
            candidate.status = "excluded"

    return records


def _add_retrieved_candidates(state: RuntimeState, step: ReasoningStep) -> None:
    """Add the entities at the other end of the retrieved triples as pending candidates."""
    exploration = state.exploration
    anchor_key = normalize_entity_name(step.anchor.anchor.value)
    direction = step.relation_selected.candidate.direction

    known = {normalize_entity_name(c.name) for c in exploration.candidates}
    # Candidates written without an ID (usually by an LLM conclusion), by name
    without_id = {
        normalize_entity_name(c.name): c
        for c in exploration.candidates
        if strip_entity_id(c.name) == c.name.strip()
    }
    retrieved = [
        t.tail.value if direction == "outgoing" else t.head.value
        for t in (step.triples_retrieved or [])
    ]
    # For each name without ID, collect the distinct entities with an ID that have this name, from existing candidates and this step's results.
    # A candidate without ID is renamed only if exactly one such entity exists.
    ids_per_name = {}
    for entity in [c.name for c in exploration.candidates] + retrieved:
        if get_entity_id(entity) is not None:
            ids_per_name.setdefault(
                normalize_entity_name(strip_entity_id(entity)), set()
            ).add(normalize_entity_name(entity))

    for triple in step.triples_retrieved or []:
        name = triple.tail.value if direction == "outgoing" else triple.head.value
        name_key = normalize_entity_name(name)
        if name_key in known or name_key == anchor_key:
            continue
        known.add(name_key)

        base = normalize_entity_name(strip_entity_id(name))
        existing = (
            without_id.pop(base, None) if len(ids_per_name.get(base, ())) == 1 else None
        )
        if existing is not None:
            # Adopt the graph name with ID so that later matches are exact
            existing.name = name
            continue

        exploration.candidates.append(
            CandidateRecord(name=name, source_iteration=state.iteration)
        )

# Exploration Summary

def _describe_step(step: ReasoningStep) -> str:
    """Describe the query of a step, e.g. "Anchor: Museum M (Q100), Relation: collection (incoming)"."""
    relation = step.relation_selected.candidate
    return f"Anchor: {step.anchor.anchor.value}, Relation: {relation.value} ({relation.direction})"


def _format_conclusion(record: ConclusionRecord) -> str:
    """
    Format a conclusion as one labeled summary line, e.g.
    "- Candidate: Max Doe (Q30); Condition: is Spanish; Status: not_satisfied; Evidence: ...".
    At most two triples are shown; unverified lines give the rejection reason, if any.
    """
    source = f"Reasoning Step {record.iteration}"
    if record.verified and record.evidence_type == "kg_triple":
        evidence = "; ".join(f"({t})" for t in record.triples[:2])
        if len(record.triples) > 2:
            evidence += f"; and {len(record.triples) - 2} more"
        evidence = f"kg_triple from {source}: {evidence}"
    elif record.verified:
        evidence = (
            f"kg_absence from {source}: no '{record.query['relation']}' relation between "
            f"{record.candidate} and {record.absent_entity}"
        )
    elif record.rejection_reason:
        evidence = f"{record.evidence_type} from {source}, rejected: {record.rejection_reason}"
    else:
        evidence = f"{record.evidence_type} from {source}"
    return (
        f"- Candidate: {record.candidate}; Condition: {record.condition}; "
        f"Status: {record.status}; Evidence: {evidence}"
    )


def _render_exploration_summary(
    state: RuntimeState, max_conclusion_lines: int, max_candidates_per_group: int
) -> str:
    """
    Render the exploration summary used in cleanup and for the final answer.
    It is rebuilt from the steps and the exploration record each time.
    Only the latest conclusion per candidate and condition is shown, and a
    verified one hides unverified ones. Long sections keep the most recent lines.
    """
    exploration = state.exploration

    # Constraint list with status first, if the request was decomposed
    lines = []
    constraints = _render_constraints(state, with_status=True)
    if constraints:
        lines.extend([constraints, ""])

    # Reasoning steps: only valid results; a discarded step gets one line
    lines.append("Detailed Reasoning Steps:")
    n_lines = len(lines)
    for i, step in enumerate(state.reasoningSteps, start=1):
        if not step.finished or step.result is None or not step.result.valid:
            continue
        if step.discarded:
            lines.append(f"Reasoning Step {i}: {_describe_step(step)} [discarded as irrelevant]")
            continue
        used = "; ".join(f"({t})" for t in step.result.triples) or "none"
        lines.append(f"Reasoning Step {i}: {_describe_step(step)}")
        lines.append(f"  Used Triples: {used}")
        lines.append(f"  Implications: {step.result.result.implications}")
    if len(lines) == n_lines:
        lines.append("none")

    # Latest conclusion per (candidate, condition); later records overwrite earlier ones
    verified = {}
    for record in exploration.conclusions:
        if record.verified:
            key = (normalize_entity_name(record.candidate), normalize_entity_name(record.condition))
            verified[key] = record
    unverified = {}
    for record in exploration.conclusions:
        key = (normalize_entity_name(record.candidate), normalize_entity_name(record.condition))
        if not record.verified and key not in verified:
            unverified[key] = record

    for title, records in (
        ("Verified facts (confirmed by the knowledge graph):", verified),
        ("Unverified assumptions (not confirmed by the knowledge graph):", unverified),
    ):
        lines.append("")
        lines.append(title)
        ordered = sorted(records.values(), key=lambda r: r.conclusion_id)
        omitted = len(ordered) - max_conclusion_lines
        if omitted > 0:
            lines.append(f"({omitted} earlier omitted)")
            ordered = ordered[omitted:]
        if not ordered:
            lines.append("none")
        for record in ordered:
            lines.append(_format_conclusion(record))

    # Excluded candidates with the condition that excluded them
    by_id = {r.conclusion_id: r for r in exploration.conclusions}
    lines.append("")
    lines.append("Excluded candidates (verified to fail a condition):")
    excluded = [c for c in exploration.candidates if c.status == "excluded"]
    if not excluded:
        lines.append("none")
    for candidate in excluded:
        reasons = [
            by_id[i]
            for i in candidate.conclusion_ids
            if by_id[i].verified and by_id[i].status == "not_satisfied"
        ]
        if reasons:
            lines.append(
                f"- {candidate.name}, fails condition: {reasons[-1].condition} "
                f"(Reasoning Step {reasons[-1].iteration})"
            )
        else:
            lines.append(f"- {candidate.name}")

    # Anchors given up in Step 2.2, with the latest reason per anchor
    latest = {}
    for record in exploration.rejected_anchors:
        latest[record["anchor"]] = record
    lines.append("")
    lines.append("Anchors given up (their relations were judged not useful in Step 2.2):")
    if not latest:
        lines.append("none")
    for record in latest.values():
        lines.append(
            f"- {record['anchor']} (Reasoning Step {record['iteration']}): {record['justification']}"
        )

    # Pending candidates grouped by the step that retrieved them.
    # Candidates with conclusions come first, the rest keep the retrieval order.
    groups: Dict[int, List[CandidateRecord]] = {}
    for candidate in exploration.candidates:
        if candidate.status == "pending":
            groups.setdefault(candidate.source_iteration, []).append(candidate)
    total = sum(len(group) for group in groups.values())
    lines.append("")
    lines.append(f"Pending candidates (not excluded so far, {total} in total):")
    if not groups:
        lines.append("none")
    for iteration, group in sorted(groups.items()):
        step = state.reasoningSteps[iteration - 1]
        tag = " [discarded as irrelevant]" if step.discarded else ""
        # Unexplored namesakes of excluded candidates first, so that they are not cut off
        namesakes = [c for c in group if _unexplored_namesake_of_excluded(state, c)]
        rest = [c for c in group if all(c is not n for n in namesakes)]
        with_conclusions = [c for c in rest if c.conclusion_ids]
        without_conclusions = [c for c in rest if not c.conclusion_ids]
        ordered = namesakes + with_conclusions + without_conclusions
        shown = "; ".join(c.name for c in ordered[:max_candidates_per_group])
        more = len(group) - max_candidates_per_group
        if more > 0:
            shown += f"; and {more} more"
        noun = "entity" if len(group) == 1 else "entities"
        lines.append(f"- Retrieved in Reasoning Step {iteration}{tag}, {len(group)} {noun}: {shown}")
    namesakes = [c.name for c in exploration.candidates if _unexplored_namesake_of_excluded(state, c)]
    if namesakes:
        lines.append("- Same name as an excluded candidate, not yet explored: " + "; ".join(namesakes))

    return "\n".join(lines)

# Selection Hints

def _render_known_entities_hint(state: RuntimeState, max_neighbors: int) -> str:
    """
    Describe the entities of the user request found in the knowledge graph and their common neighbors
    for anchor selection (Step 2.1). Graph entities of one mention are shown together.
    Pairs without common neighbors are not shown; pairs with more than max_neighbors are shown as a count.
    Returns "" if no entity of the request was found (e.g. when the hint is switched off).
    """
    groups = []
    for record in state.exploration.known_entities:
        if not record["entities"]:
            continue
        group = " / ".join(record["entities"])
        if len(record["entities"]) > 1:
            group += " (same name)"
        groups.append(group)
    if not groups:
        return ""
    lines = ["Entities of the user request found in the knowledge graph: " + "; ".join(groups)]

    pair_lines = []
    for pair in state.exploration.common_neighbors:
        neighbors = pair["neighbors"]
        if not neighbors:
            continue
        if len(neighbors) > max_neighbors:
            shown = f"{len(neighbors)} entities, not listed"
        else:
            shown = "; ".join(neighbors)
        pair_lines.append(f"- {pair['entity_a']} and {pair['entity_b']}: {shown}")
    if pair_lines:
        lines.append(
            "Entities directly linked to two of them "
            "(found by the program; not yet retrieved in a reasoning step):"
        )
        lines.extend(pair_lines)
    return "\n".join(lines) + "\n"


def _render_rejected_in_step(state: RuntimeState) -> str:
    """
    List the anchors given up in Step 2.2 of the current reasoning step, with their justification.
    Nothing new is retrieved between giving an anchor up and selecting the next one,
    so they should not be selected again in this step. Earlier steps are shown in the summary.
    Returns "" if no anchor was given up in this step.
    """
    lines = []
    listed = []
    for record in state.exploration.rejected_anchors:
        if record["iteration"] != str(state.iteration) or record["anchor"] in listed:
            continue
        listed.append(record["anchor"])
        lines.append(f"- {record['anchor']}: {record['justification']}")
    if not lines:
        return ""
    return (
        "Anchors given up in this step after seeing their relations. "
        "Do not select them again in this step:\n" + "\n".join(lines) + "\n"
    )


# Same-name entities

def _same_name_key(name: str) -> str:
    """Name without its ID, normalized, to find different entities that share a name."""
    return normalize_entity_name(strip_entity_id(name))


def _entity_exploration_status(state: RuntimeState, name: str) -> str:
    """
    Describe what was done with an entity, for the same-name note. The first match is returned:
    anchor of the current step, excluded, relations checked as anchor in earlier steps,
    given up as anchor, or not yet explored.
    Names are compared with their ID, so entities that only share a name are kept apart.
    """
    key = normalize_entity_name(name)
    exploration = state.exploration
    current = state.reasoningSteps[-1] if state.reasoningSteps else None
    if (
        current is not None
        and current.anchor is not None
        and current.anchor.valid
        and current.triples_retrieved is not None
        and normalize_entity_name(current.anchor.anchor.value) == key
    ):
        return "anchor of this step"

    by_id = {r.conclusion_id: r for r in exploration.conclusions}
    for candidate in exploration.candidates:
        if candidate.status == "excluded" and normalize_entity_name(candidate.name) == key:
            reasons = [
                by_id[i]
                for i in candidate.conclusion_ids
                if i in by_id and by_id[i].verified and by_id[i].status == "not_satisfied"
            ]
            if reasons:
                return (
                    f"excluded in Step {reasons[-1].iteration} "
                    f"(fails condition: {reasons[-1].condition})"
                )
            return "excluded"

    checked = []
    for i, step in enumerate(state.reasoningSteps[:-1], start=1):
        if (
            step.anchor is None
            or not step.anchor.valid
            or step.triples_retrieved is None
            or step.relation_selected is None
            or step.relation_selected.candidate is None
        ):
            continue
        if normalize_entity_name(step.anchor.anchor.value) == key:
            checked.append(f"{step.relation_selected.candidate.value} in Step {i}")
    if checked:
        shown = ", ".join(checked[:3])
        if len(checked) > 3:
            shown += f", and {len(checked) - 3} more"
        return f"checked relations: {shown}"

    for record in exploration.rejected_anchors:
        if normalize_entity_name(record["anchor"]) == key:
            return f"given up as anchor in Step {record['iteration']}"
    return "not yet explored"


def _render_namesakes(state: RuntimeState, step: ReasoningStep, max_lines: int = 10) -> str:
    """
    Note the entities of this step (the anchor and the other ends of the retrieved triples)
    that share their name with another known entity of a different ID, with what was done
    with each ID. Only names with an ID are considered. Returns "" if there are none.
    """
    direction = step.relation_selected.candidate.direction
    in_step = [step.anchor.anchor.value] + [
        t.tail.value if direction == "outgoing" else t.head.value
        for t in step.triples_retrieved or []
    ]
    # Name without ID -> {ID: full name}, entities of this step first
    groups: Dict[str, Dict[str, str]] = {}
    for name in in_step + [c.name for c in state.exploration.candidates]:
        entity_id = get_entity_id(name)
        if entity_id is not None:
            groups.setdefault(_same_name_key(name), {}).setdefault(entity_id, name)
    step_keys = {_same_name_key(name) for name in in_step if get_entity_id(name) is not None}

    lines = []
    for key, members in groups.items():
        if key not in step_keys or len(members) < 2:
            continue
        parts = [
            f"{entity_id} ({_entity_exploration_status(state, name)})"
            for entity_id, name in members.items()
        ]
        lines.append(f"- {strip_entity_id(next(iter(members.values())))}: " + "; ".join(parts))
    if not lines:
        return ""
    shown = lines[:max_lines]
    if len(lines) > max_lines:
        shown.append(f"- and {len(lines) - max_lines} more names")
    return (
        "Different entities that share a name (check each ID separately; "
        "a result for one ID does not apply to the other):\n" + "\n".join(shown)
    )


def _unexplored_namesake_of_excluded(state: RuntimeState, candidate: CandidateRecord) -> bool:
    """
    True if a pending candidate shares its name with an excluded candidate of a different ID
    and was not yet explored.
    """
    entity_id = get_entity_id(candidate.name)
    if entity_id is None or candidate.status != "pending":
        return False
    key = _same_name_key(candidate.name)
    has_excluded_namesake = any(
        other.status == "excluded"
        and get_entity_id(other.name) not in (None, entity_id)
        and _same_name_key(other.name) == key
        for other in state.exploration.candidates
    )
    return (
        has_excluded_namesake
        and _entity_exploration_status(state, candidate.name) == "not yet explored"
    )


def _reached_output_limit(llm, message) -> bool:
    """True if the LLM response was cut off at the output token limit."""
    if message is None:
        return False
    metadata = getattr(message, "response_metadata", None) or {}
    if metadata.get("finish_reason") == "length":
        return True
    max_tokens = getattr(llm, "max_tokens", None)
    output_tokens = (getattr(message, "usage_metadata", None) or {}).get("output_tokens")
    return bool(max_tokens) and output_tokens is not None and output_tokens >= max_tokens


def _is_excluded_candidate(state: RuntimeState, name: str) -> bool:
    """True if name refers to a candidate that is excluded in the exploration record."""
    candidate = state.exploration.find_candidate(name)
    return candidate is not None and candidate.status == "excluded"


def _render_anchor_hint(state: RuntimeState, max_options: int) -> str:
    """
    Describe the action and plan of the previous reasoning step for anchor selection (Step 2.1).
    The listed entities depend on the action:
    - continue_path: anchor of the previous step and entities at the other end of the previous step's Used Triples
      (of all its retrieved triples if it used none)
    - switch_candidate: pending candidates
    - backtrack: anchors of earlier reasoning steps
    The list is only a hint; any existing entity is accepted. Returns "" in the first iteration.
    """
    if len(state.reasoningSteps) < 2:
        return ""
    previous_iteration = len(state.reasoningSteps) - 1
    previous = state.reasoningSteps[-2]
    if previous.result is None or not previous.result.valid or previous.result.result is None:
        return ""
    result = previous.result.result
    namesakes: List[str] = []

    if result.action == "continue_path":
        direction = previous.relation_selected.candidate.direction
        triples = previous.result.triples or previous.triples_retrieved or []
        names = [previous.anchor.anchor.value] + [t.tail.value if direction == "outgoing" else t.head.value for t in triples]
        title = f"Anchor and Entities found in Reasoning Step {previous_iteration}"
    elif result.action == "switch_candidate":
        pending = [c for c in state.exploration.candidates if c.status == "pending"]
        # Unexplored namesakes of excluded candidates first, so that they are not cut off
        namesakes = [c.name for c in pending if _unexplored_namesake_of_excluded(state, c)]
        names = namesakes + [c.name for c in pending]
        title = "Pending candidates"
    elif result.action == "backtrack":
        names = [
            step.anchor.anchor.value
            for step in state.reasoningSteps[:-1]
            if step.anchor is not None and step.anchor.valid
        ]
        title = "Anchors of earlier reasoning steps"
    else:
        return ""

    names = list(dict.fromkeys(names))
    shown = "; ".join(names[:max_options]) or "none"
    if len(names) > max_options:
        shown += f"; and {len(names) - max_options} more"

    planned = result.next_anchor or "none"
    if result.next_anchor and _render_rejected_in_step(state):
        planned += " (no longer binding: an anchor was given up in this step, see below)"
    elif result.next_anchor and _is_excluded_candidate(state, result.next_anchor):
        planned += " (an excluded candidate: select it only to explore a relation not yet explored for it)"

    lines = [
        f"Previous action (Reasoning Step {previous_iteration}): {result.action}",
        f"Planned next anchor: {planned}",
        f"{title}: {shown}",
    ]
    if namesakes:
        lines.append("Same name as an excluded candidate, not yet explored: " + "; ".join(namesakes))
    return "\n".join(lines) + "\n"


def _render_explored_relations(state: RuntimeState) -> str:
    """
    List the relation-direction pairs already retrieved for the current anchor in earlier steps,
    e.g. "collection (incoming) in Reasoning Step 1". Returns "" if there are none.
    """
    anchor = state.reasoningSteps[-1].anchor.anchor.value
    explored = []
    for i, step in enumerate(state.reasoningSteps[:-1], start=1):
        if step.triples_retrieved is None or step.relation_selected is None:
            continue
        relation = step.relation_selected.candidate
        if relation is None or step.anchor.anchor.value != anchor:
            continue
        tag = " [discarded as irrelevant]" if step.discarded else ""
        explored.append(f"{relation.value} ({relation.direction}) in Reasoning Step {i}{tag}")
    if not explored:
        return ""
    return (
        "Relation-direction pairs already explored for this anchor: "
        + "; ".join(explored)
        + ". Select a different pair unless repeating one is necessary; "
        "do not repeat a pair discarded as irrelevant.\n"
    )

# Request Decomposition

def _constraint_term(term: str, records: List[Dict[str, Any]], entities_exist: Any) -> str:
    """
    Turn the subject or object of a constraint written by the LLM into a known entity ID or a variable.
    records is ExplorationRecord.known_entities; a new known entity is appended to it.
    entities_exist is the entities_exist tool.
    - A variable ('?x') or an ID of the form E<number> is returned unchanged
      (an ID that is not in records also stays as written).
    - A name equal to an existing mention (ignoring letter case) returns the ID of that mention.
    - Any other name is verified like an extracted name and appended as a new known entity (E4, E5, ...);
      its ID is returned. Its entities are empty if the name is not found in the graph.
    An empty term is returned unchanged.
    """
    term = term.strip()
    if not term or term.startswith("?") or re.fullmatch(r"E\d+", term):
        return term

    for record in records:
        if record["mention"].casefold() == term.casefold():
            return record["id"]

    result: QueryResultEntitiesExist = entities_exist.invoke(
        {"entities": [term], "retrieve_alternatives": True}
    )
    entities = []
    if result.success and result.results:
        entities = _resolve_known_entity(result.results[0])
    new_id = f"E{len(records) + 1}"
    records.append({"id": new_id, "mention": term, "entities": entities})
    return new_id


def _render_constraints(state: RuntimeState, with_status: bool, max_candidates: int = 5) -> str:
    """
    Render the constraint list of the user request with the known entities it refers to.
    with_status adds to each constraint the candidates of its latest conclusions, grouped as
    satisfied / not satisfied (verified) and unverified, or 'not yet checked' if there are none.
    A conclusion counts only if its constraint_id, ignoring letter case, is an ID of the list;
    per candidate the latest conclusion is used, and a verified one hides unverified ones.
    At most max_candidates candidates are shown per group.
    Returns "" if there are no constraints (e.g. when request decomposition is switched off).
    """
    exploration = state.exploration
    if not exploration.constraints:
        return ""

    # Known entities: one graph name, a few names of the same name, a count, or not found
    entity_parts = []
    for record in exploration.known_entities:
        entities = record["entities"]
        if not entities:
            shown = f"'{record['mention']}' (not found in the knowledge graph)"
        elif len(entities) == 1:
            shown = entities[0]
        elif len(entities) <= 3:
            shown = " / ".join(entities) + " (same name)"
        else:
            shown = f"'{record['mention']}' ({len(entities)} graph entities with this name)"
        entity_parts.append(f"{record['id']} = {shown}")

    lines = [
        "Constraints of the request (written before exploration; E = known entity, ?x = unknown entity):"
    ]
    if entity_parts:
        lines.append("; ".join(entity_parts))

    # Latest conclusion per constraint and candidate; key: (constraint ID in upper case, candidate)
    latest = {}
    if with_status:
        valid_ids = {constraint["id"].upper() for constraint in exploration.constraints}
        for record in exploration.conclusions:
            constraint_id = (record.constraint_id or "").upper()
            if constraint_id not in valid_ids:
                continue
            key = (constraint_id, normalize_entity_name(record.candidate))
            previous = latest.get(key)
            if previous is not None and previous.verified and not record.verified:
                continue
            latest[key] = record

    for constraint in exploration.constraints:
        line = (
            f"- {constraint['id']}: {constraint['subject']} - {constraint['relation']} - "
            f"{constraint['object']}"
        )
        if with_status:
            groups = {"satisfied": [], "not satisfied": [], "unverified": []}
            for (constraint_id, _), record in latest.items():
                if constraint_id != constraint["id"].upper():
                    continue
                if record.verified and record.status == "satisfied":
                    label = "satisfied"
                elif record.verified and record.status == "not_satisfied":
                    label = "not satisfied"
                else:
                    label = "unverified"
                groups[label].append(f"{record.candidate} [Step {record.iteration}]")
            parts = []
            for label, items in groups.items():
                if not items:
                    continue
                shown = "; ".join(items[:max_candidates])
                if len(items) > max_candidates:
                    shown += f"; and {len(items) - max_candidates} more"
                parts.append(f"{label}: {shown}")
            line += " | " + (" | ".join(parts) if parts else "not yet checked")
        lines.append(line)

    lines.append(prompts.CONSTRAINTS_NOTE)
    return "\n".join(lines)


class ARK_V2(Agent):
    """A multi-hop reasoning agent that uses a knowledge graph to answer user requests."""

    def __init__(
        self,
        question: str = None,
        question_type=QuestionTypes.YES_NO,
        draw_graph: bool = False,
    ):
        super().__init__(
            name="ark_v2",
        )
        self._graph_interface = GraphInterface()
        self._question_type = question_type
        self.graph: CompiledStateGraph = self._create_graph(draw=draw_graph)
        if question:
            self.set_initial_state(question)
        self.logger.info("Initialized knowledge graph agent.")

    def load_configuration(
        self, config: Dict[str, Any], random_seed: Optional[int] = None
    ) -> None:
        """Load the configuration from a dictionary, commonly retrieved from a database"""

        # Check if the config contains prompt templates
        self._load_llm(config, random_seed=random_seed)
        self._add_tools(self.llm)
        self._load_prompt_templates()
        self.max_reasoning_steps = config.get("max_reasoning_steps", 8)
        self.max_attempts = config.get("max_attempts", 5)
        self.recursion_limit = config.get("recursion_limit", 200)
        self.complete_answer_qids = config.get("complete_answer_qids", False)
        self.max_conclusion_lines = config.get("max_conclusion_lines", 30)
        self.max_candidates_per_group = config.get("max_candidates_per_group", 10)
        self.known_entities_hint = config.get("known_entities_hint", False)
        self.request_decomposition = config.get("request_decomposition", False)
        self.max_common_neighbors = config.get("max_common_neighbors", 10)
        # Copy of the LLM for known entity extraction and request decomposition: the same model and settings,
        # but its own temperature (default 0), since both should not vary between runs
        extraction_temperature = config.get("known_entities_temperature", 0.0)
        self.extraction_llm = None
        if self.llm is not None:
            self.extraction_llm = self.llm.model_copy(update={"temperature": extraction_temperature})
        # Copy of the LLM for the reasoning and answer generation nodes: the same model and settings,
        # but its own output token limit, since both think longer than other nodes
        self.reasoning_max_tokens = config.get("reasoning_max_tokens", 3000)
        self.reasoning_llm = None
        if self.llm is not None:
            self.reasoning_llm = self.llm.model_copy(update={"max_tokens": self.reasoning_max_tokens})

    def load_configuration_from_file(self, file_path: str) -> None:
        """Load the configuration from a JSON file"""
        with open(file_path, "r") as file:
            config = json.load(file)
        self.load_configuration(config)

    def load_graph_data(self, graph_data: List[List]) -> None:
        if graph_data:
            self._graph_interface.load_graph_data(graph_data)
            self.logger.info(f"Set Graph with {len(graph_data)} entries.")

    def _load_llm(
        self, config: Dict[str, Any], random_seed: Optional[int] = None
    ) -> None:
        """Load the LLM from the configuration"""
        if "llm" not in config:
            if self.llm is None:
                self.logger.warning(
                    "Caution: No LLM configuration found in the provided config and no LLM is set."
                )
            else:
                return
        else:
            llm_config = config["llm"]
            if "model" not in llm_config:
                raise ValueError("LLM configuration must contain a 'model' field.")
            llm_kwargs = {"name": llm_config["model"]}
            if "temperature" in llm_config:
                llm_kwargs["temperature"] = llm_config["temperature"]
            if "top_p" in llm_config:
                llm_kwargs["top_p"] = llm_config["top_p"]
            if "min_p" in llm_config:
                llm_kwargs["min_p"] = llm_config["min_p"]
            if "top_k" in llm_config:
                llm_kwargs["top_k"] = llm_config["top_k"]
            if "seed" in llm_config:
                llm_kwargs["seed"] = llm_config["seed"]
            elif random_seed is not None:
                llm_kwargs["seed"] = random_seed

            if "reasoning_effort" in llm_config:
                llm_kwargs["reasoning_effort"] = llm_config["reasoning_effort"]

            llm_object = get_llm(**llm_kwargs)
            self.llm = llm_object

    def _load_prompt_templates(self, config: Optional[Dict[str, Any]] = None) -> None:
        if config is None:
            self._add_prompt_templates()
        else:
            for template_name, template_config in config["prompt_templates"].items():
                self.add_prompt_template(
                    template_name,
                    ChatPromptTemplate.from_messages(template_config["messages"]),
                )

    def _add_tools(self, llm: ChatOllama):
        for tool_name, tool in self._graph_interface.tool_registry.items():
            self.add_tool(tool_name, tool)
        llm.bind_tools(tools=self.tool_registry.values())

    def _add_prompt_templates(self):
        """static method to add required prompt templates from template file"""
        self.add_prompt_template(
            "system_description", prompts.get_prompt_system_description()
        )
        self.add_prompt_template(
            "extract_known_entities", prompts.get_prompt_extract_known_entities()
        )
        self.add_prompt_template(
            "choose_known_entity", prompts.get_prompt_choose_known_entity()
        )
        self.add_prompt_template(
            "decompose_request", prompts.get_prompt_decompose_request()
        )
        self.add_prompt_template("select_anchor", prompts.get_prompt_select_anchor())
        self.add_prompt_template(
            "select_relation", prompts.get_prompt_select_relation()
        )
        self.add_prompt_template(
            "perform_reasoning", prompts.get_prompt_perform_reasoning()
        )
        self.add_prompt_template(
            "summarize_reasoning", prompts.get_prompt_summarize_reasoning()
        )
        self.add_prompt_template(
            "create_final_answer", prompts.get_prompt_create_final_answer()
        )

    def set_initial_state(
        self, question: str, question_type: QuestionTypes = QuestionTypes.YES_NO
    ) -> None:
        """Set the initial state including the user's question and the system description for the agent"""
        self._question_type = question_type
        system_description = self.get_message_from_prompt_template("system_description")
        self.initial_state = RuntimeState(question=question)
        self.initial_state.extend_messages(system_description)
        self.initial_state.append_message(HumanMessage(content=question))

        # vectorize the subgraph
        self._graph_interface.graph.vectorize(head_nodes_only=False)

    # Known Entities

    def _verify_known_entity(self, question: str, name: str) -> List[str]:
        """
        Map an entity name written by the LLM to the graph entities it refers to.
        First by name in the whole graph (_find_known_entity); if no graph entity has the same name,
        the LLM chooses among the entities with the closest embeddings (_choose_known_entity).
        Returns [] if neither finds an entity.
        """
        entities = _find_known_entity(name, self._graph_interface.graph.graph.nodes)
        if entities:
            return entities
        return self._choose_known_entity(question, name)

    def _choose_known_entity(self, question: str, name: str, k: int = 5) -> List[str]:
        """
        Let the LLM choose the graph entity that a name refers to, among the k entities
        with the closest embeddings (e.g. the same entity under a longer name).
        Returns [the chosen entity], or [] if the LLM chooses none, its choice is not
        one of the candidates, or the call fails.
        """
        try:
            candidates = []
            for hit in self._graph_interface.graph.get_close_nodes(name, k):
                candidates.append(hit["node"])
            if not candidates:
                return []
            lines = []
            for candidate in candidates:
                lines.append(f"- {candidate}")
            prompt = self.get_message_from_prompt_template(
                "choose_known_entity",
                {
                    "question": question,
                    "mention": name,
                    "candidates": "\n".join(lines),
                    "schema": json.dumps(KnownEntityChoice.model_json_schema()),
                },
            )
            choice = self.extraction_llm.with_structured_output(KnownEntityChoice).invoke(prompt)
            chosen = choice.entity.strip()
        except Exception as error:
            self.logger.warning(f"Known entity choice for '{name}' failed: {error}")
            return []

        if not chosen:
            return []
        # The LLM may leave out the ID; map the choice back to a candidate
        chosen = _resolve_entity_name(chosen, candidates)
        return [chosen] if chosen in candidates else []

    def _create_graph(self, draw: bool = True) -> CompiledStateGraph:

        # Known Entities

        def extract_known_entities(state: RuntimeState) -> RuntimeState:
            """Extract the entities named in the user request and find their common neighbors (once per question)."""
            # Also needed by request decomposition, whose constraints refer to the known entities
            if not (self.known_entities_hint or self.request_decomposition):
                return state

            # The prompt is only sent for this call and not kept in the message history
            prompt = self.get_message_from_prompt_template(
                "extract_known_entities",
                {"schema": json.dumps(KnownEntities.model_json_schema())},
            )
            try:
                extracted = self.extraction_llm.with_structured_output(KnownEntities).invoke(
                    state.messages + prompt
                )
                names = extracted.names
            except Exception as error:
                self.logger.warning(f"Known entity extraction failed: {error}")
                names = []

            # Verify each name and keep the graph entities it refers to
            records = []
            seen = []
            for name in names:
                name = name.strip()
                if not name or name in seen:
                    continue
                seen.append(name)
                entities = self._verify_known_entity(state.question, name)
                records.append(
                    {"id": f"E{len(records) + 1}", "mention": name, "entities": entities}
                )
            state.exploration.known_entities = records

            # Common neighbors of every two graph entities from different mentions
            pairs = []
            for i in range(len(records)):
                for j in range(i + 1, len(records)):
                    for entity_a in records[i]["entities"]:
                        for entity_b in records[j]["entities"]:
                            if entity_a == entity_b:
                                continue
                            result: QueryResultGetEntities = self.get_tool_by_name(
                                "get_common_neighbors"
                            ).invoke({"entity_a": entity_a, "entity_b": entity_b})
                            neighbors = result.results if result.success else []
                            pairs.append(
                                {"entity_a": entity_a, "entity_b": entity_b, "neighbors": neighbors}
                            )
            state.exploration.common_neighbors = pairs

            lines = []
            for record in records:
                found = ", ".join(record["entities"]) or "not found"
                lines.append(f"{record['id']}: {record['mention']} -> {found}")
            state.append_message(
                AIMessage(content="Result (Known entities):\n" + ("\n".join(lines) or "none"))
            )
            return state

        # Request Decomposition

        def decompose_request(state: RuntimeState) -> RuntimeState:
            """Split the user request into single-relation constraints (once per question)."""
            if not self.request_decomposition:
                return state

            # The prompt is only sent for this call and not kept in the message history;
            # the known entities are already in the history as the result of extract_known_entities
            prompt = self.get_message_from_prompt_template(
                "decompose_request",
                {"schema": json.dumps(RequestDecomposition.model_json_schema())},
            )
            try:
                decomposition = self.extraction_llm.with_structured_output(
                    RequestDecomposition
                ).invoke(state.messages + prompt)
                items = decomposition.constraints
                answer_type = decomposition.answer_type
            except Exception as error:
                self.logger.warning(f"Request decomposition failed: {error}")
                return state

            # Names are replaced by known entity IDs; names not yet known are verified and added (E4, E5, ...)
            records = list(state.exploration.known_entities)
            entities_exist = self.get_tool_by_name("entities_exist")
            constraints = []
            for item in items:
                constraints.append(
                    {
                        "id": f"C{len(constraints) + 1}",
                        "subject": _constraint_term(item.subject, records, entities_exist),
                        "relation": item.relation.strip(),
                        "object": _constraint_term(item.object, records, entities_exist),
                    }
                )
            state.exploration.known_entities = records
            state.exploration.constraints = constraints
            state.exploration.answer_type = answer_type.strip() or None

            # The constraint list is shown before the first step; later the summary shows it
            rendered = _render_constraints(state, with_status=False)
            if rendered:
                state.append_message(AIMessage(content="Result (Constraints):\n" + rendered))
            return state

        def initialize_reasoning_step(state: RuntimeState) -> RuntimeState:
            """Initialize a new reasoning step"""
            state.iteration += 1
            state.currentState = AgentState.NEW_REASONING_STEP
            state.reasoningSteps.append(ReasoningStep(anchor=AnchorVerified()))
            return state

        # Anchor Selection

        def prompt_select_anchor(state: RuntimeState) -> RuntimeState:
            current_reasoning_step = state.reasoningSteps[-1]
            current_anchor: AnchorVerified = current_reasoning_step.anchor

            failed_attempts_prompt = _render_rejected_in_step(state)
            if (
                current_anchor.attempt >= 1
                and current_anchor.verificationResults is not None
                and not current_anchor.valid
            ):
                failed_attempts_prompt += f"You previously selected the anchor candidate {current_anchor.anchor.value} which does not exist in the knowledge graph. \n"
                for entity in current_anchor.verificationResults.results:
                    if not entity.verified:
                        failed_attempts_prompt += f"Closely related existing entities to candidate {entity.value}: {entity.alternatives}\n"
            # The previous attempt could not be parsed
            if current_anchor.attempt >= 1 and current_anchor.anchor is None:
                if current_anchor.output_limit_reached:
                    failed_attempts_prompt += (
                        "Your previous answer reached the output token limit before the JSON was complete. "
                        "Keep your reasoning short and write the JSON answer.\n"
                    )
                else:
                    failed_attempts_prompt += (
                        "The previous attempt did not produce a valid structured anchor selection. "
                        "Return the fields of the schema as top-level fields.\n"
                    )

            prompt = self.get_message_from_prompt_template(
                "select_anchor",
                {
                    "iteration": state.iteration,
                    "attempt": current_anchor.attempt,
                    "known_entities_hint": _render_known_entities_hint(state, self.max_common_neighbors),
                    "action_hint": _render_anchor_hint(state, self.max_candidates_per_group),
                    "failed_attempts": failed_attempts_prompt,
                    "schema": json.dumps(Anchor.model_json_schema()),
                },
            )
            state.extend_messages(prompt)
            return state

        def select_anchor(state: RuntimeState) -> RuntimeState:
            """Select an anchor node"""
            state.currentState = AgentState.SELECT_ANCHOR
            current_reasoning_step = state.reasoningSteps[-1]
            current_anchor: AnchorVerified = current_reasoning_step.anchor
            current_anchor.attempt += 1

            # use llm to generate an anchor candidate; an unparseable answer counts as an invalid attempt
            response = self.llm.with_structured_output(Anchor, include_raw=True).invoke(
                state.messages
            )
            if response["parsing_error"] is not None:
                current_anchor.anchor = None
                current_anchor.verificationResults = None
                current_anchor.valid = False
                # A cut-off answer needs different feedback than a schema error
                current_anchor.output_limit_reached = _reached_output_limit(self.llm, response["raw"])
                self.logger.warning(
                    "Anchor output parsing failed (attempt %s, output limit reached: %s): %s",
                    current_anchor.attempt,
                    current_anchor.output_limit_reached,
                    type(response["parsing_error"]).__name__,
                )
                if current_anchor.attempt >= self.max_attempts:
                    state.termination_reason = "anchor_attempt_limit"
                return state
            if response["parsed"] is None:
                raise RuntimeError(
                    "Structured anchor output returned neither a parsed result nor a parsing error."
                )
            current_anchor.anchor = response["parsed"]
            current_anchor.output_limit_reached = False

            # verify that anchor candidate exists
            tool_result: QueryResultEntitiesExist = self.get_tool_by_name(
                "entities_exist"
            ).invoke(
                {
                    "entities": [current_anchor.anchor.value],
                    "retrieve_alternatives": True,
                }
            )

            current_anchor.verificationResults = tool_result

            # all entities in current_anchor.verificationResults.results must have the verified field set to True
            current_anchor.valid = all(
                entity.verified for entity in current_anchor.verificationResults.results
            )

            if (
                not current_anchor.valid
                and current_anchor.attempt >= self.max_attempts
            ):
                state.termination_reason = "anchor_attempt_limit"

            state.append_message(
                AIMessage(
                    content=f"Result (Iteration {state.iteration}, Step 2.1., Attempt {current_anchor.attempt}): \nValid: {current_anchor.valid} \nSelected anchor entity: {current_anchor.anchor.value}",
                )
            )

            return state

        def _route_select_anchor(state: RuntimeState) -> str:
            """Route based on the validity of the anchor candidate"""
            current_reasoning_step = state.reasoningSteps[-1]
            if current_reasoning_step.anchor.valid:
                return "retrieve_relations"
            elif current_reasoning_step.anchor.attempt >= self.max_attempts:
                return "generate_answer"
            else:
                return "prompt_select_anchor"

        # Relation Selection

        def retrieve_relations(state: RuntimeState) -> RuntimeState:
            current_reasoning_step = state.reasoningSteps[-1]
            anchor_value: str = current_reasoning_step.anchor.anchor.value

            edges: QueryResultGetEdges = self.get_tool_by_name("get_edges").invoke(
                {"entities": [anchor_value], "direction": "both"}
            )

            if not edges.success:
                raise ValueError(
                    f"Failed to retrieve relations for anchor entity {anchor_value}: {edges.errors}"
                )
            current_reasoning_step.relations_retrieved = edges.results
            current_reasoning_step.relation_selected = None

            relation_pairs = dict.fromkeys(
                (edge.get_relation(), edge.value["direction"])
                for edge in edges.results
            )

            available_relations = [
                {"relation": relation, "direction": direction}
                for relation, direction in relation_pairs
            ]

            state.append_message(
                SystemMessage(
                    content=f"Relations connected to entity {anchor_value}: {json.dumps(available_relations, ensure_ascii=False)}",
                )
            )
            return state

        def _route_retrieve_relations(state: RuntimeState) -> str:
            """Route the state based on the retrieved relations"""
            current_reasoning_step = state.reasoningSteps[-1]
            if len(current_reasoning_step.relations_retrieved) > 0:
                return "prompt_select_relation"
            else:
                return "prompt_select_anchor"

        def prompt_select_relation(state: RuntimeState) -> RuntimeState:
            current_reasoning_step = state.reasoningSteps[-1]

            if not current_reasoning_step.relation_selected:
                # If no relations were selected yet, we initialize the relations_selected field
                current_reasoning_step.relation_selected = RelationVerified()

            relation_verified = current_reasoning_step.relation_selected

            summary = ""
            if relation_verified.attempt > 0:
                if relation_verified.candidate is None:
                    if relation_verified.output_limit_reached:
                        summary = (
                            "Your previous answer reached the output token limit before the JSON was complete. "
                            "Keep your reasoning short and write the JSON answer.\n"
                        )
                    else:
                        summary = (
                            "The previous attempt did not produce a valid structured relation selection. "
                            "Return both 'value' and 'direction' as top-level fields. "
                            "Do not place these fields inside 'justification'.\n"
                        )
                else:
                    summary = (
                        f'You have previously attempted to select the relation "{relation_verified.candidate.value}" '
                        f'with direction "{relation_verified.candidate.direction}", '
                        "but this selection did not pass validation for the current anchor.\n"
                    )
                    if relation_verified.edge is not None and relation_verified.edge.alternatives:
                        summary += (
                            f'The semantically closest relations to your selection were: {relation_verified.edge.alternatives}. \n'
                        )
            relation_pairs = dict.fromkeys(
                (edge.get_relation(), edge.value["direction"])
                for edge in current_reasoning_step.relations_retrieved
            )

            available_relations = [
                {"relation": relation, "direction": direction}
                for relation, direction in relation_pairs
            ]
            # Add the prompt for selecting relation candidates
            prompt = self.get_message_from_prompt_template(
                "select_relation",
                {
                    "iteration": state.iteration,
                    "attempt": relation_verified.attempt,
                    "anchor": current_reasoning_step.anchor.anchor.value,
                    "available_relations": json.dumps(
                        available_relations,
                        ensure_ascii=False,
                    ),
                    "max_number_of_relations": 3,
                    "explored_relations": _render_explored_relations(state),
                    "summary_previous_attempts": summary,
                    "schema": json.dumps(Relation.model_json_schema()),
                },
            )
            state.extend_messages(prompt)
            return state

        def select_relation(state: RuntimeState) -> RuntimeState:
            state.currentState = AgentState.SELECT_RELATION
            current_reasoning_step = state.reasoningSteps[-1]
            relation_verified = current_reasoning_step.relation_selected
            relation_verified.attempt += 1

            # Reset results for this attempt while preserving the retry count.
            relation_verified.candidate = None
            relation_verified.edge = None
            relation_verified.valid = False
            relation_verified.output_limit_reached = False

            response = self.llm.with_structured_output(
                Relation,
                include_raw=True,
            ).invoke(state.messages)

            parsed = response["parsed"]
            parsing_error = response["parsing_error"]

            if parsing_error is not None:
                # A cut-off answer needs different feedback than a schema error
                relation_verified.output_limit_reached = _reached_output_limit(
                    self.llm, response["raw"]
                )
                self.logger.warning(
                    "Relation output parsing failed (attempt %s, output limit reached: %s): %s",
                    relation_verified.attempt,
                    relation_verified.output_limit_reached,
                    type(parsing_error).__name__,
                )

                if relation_verified.attempt >= self.max_attempts:
                    state.termination_reason = "relation_attempt_limit"
                return state

            if parsed is None:
                raise RuntimeError(
                    "Structured relation output returned neither a parsed "
                    "result nor a parsing error."
                )

            relations_selected: Relation = parsed
            relation_verified.candidate = relations_selected

            if relations_selected.value == "":
                # Record the anchor given up for Step 2.1 and the summary
                state.exploration.rejected_anchors.append(
                    {
                        "anchor": current_reasoning_step.anchor.anchor.value,
                        "iteration": str(state.iteration),
                        "justification": relations_selected.justification,
                    }
                )
                state.append_message(
                    AIMessage(
                        content=(
                            "Requested a new anchor using an explicit empty "
                            "relation value. "
                            f"Justification: {relations_selected.justification}"
                        )
                    )
                )

                if current_reasoning_step.anchor.attempt >= self.max_attempts:
                    state.termination_reason = "anchor_attempt_limit"
                return state

            # check if the relation exists in the graph
            tool_result: QueryResultRelationsExist = self.get_tool_by_name(
                "relations_exist"
            ).invoke(
                {
                    "relations": [relations_selected.value],
                    "head": current_reasoning_step.anchor.anchor.value,
                    "direction": relations_selected.direction,
                    "retrieve_alternatives": True,
                    "num_alternatives": 2,
                }
            )
            if not tool_result.success:
                raise ValueError(
                    "Failed to verify relation "
                    f"{relations_selected.value!r} "
                    f"with direction {relations_selected.direction!r} "
                    f"for anchor {current_reasoning_step.anchor.anchor.value!r}: "
                    f"{tool_result.errors}"
                )

            if len(tool_result.results) != 1:
                raise ValueError(
                    "Expected exactly one relation verification result, "
                    f"got {len(tool_result.results)}."
                )
            relation_verified.edge = tool_result.results[0]
            relation_verified.valid = relation_verified.edge.verified

            if (
                not relation_verified.valid
                and relation_verified.attempt >= self.max_attempts
            ):
                state.termination_reason = "relation_attempt_limit"
            state.append_message(
                AIMessage(
                    content=(
                        f"Result (Iteration {state.iteration}, Step 2.2., "
                        f"Attempt {relation_verified.attempt}): "
                        f"\nValid: {relation_verified.valid}"
                        f"\nSelected Relation: {relation_verified.candidate.value}"
                        f"\nSelected Direction: {relation_verified.candidate.direction}"
                    )  
                )
            )
            return state

        def _route_select_relation(state: RuntimeState) -> str:
            """
            Route the state to the next step based on the relation candidates validation
            Distinguish valid selections, anchor changes, and failed attempts.
            """
            current_step = state.reasoningSteps[-1]
            selection = current_step.relation_selected

            if selection.valid:
                return "retrieve_triples"

            if (
                selection.candidate is not None
                and selection.candidate.value == ""
            ):
                if current_step.anchor.attempt >= self.max_attempts:
                    return "generate_answer"
                return "prompt_select_anchor"

            if selection.attempt >= self.max_attempts:
                return "generate_answer"

            return "prompt_select_relation"

        # Triple Selection

        def retrieve_triples(state: RuntimeState) -> RuntimeState:
            """An automated node that retrieves knowledge from the knowledge graph"""
            current_reasoning_step = state.reasoningSteps[-1]

            # We expect AI messages the last message to be an AI message with the selected anchor entity
            retrieved_triples: QueryResultGetTriples = self.get_tool_by_name(
                "get_triples"
            ).invoke(
                {
                    "anchorEntity": current_reasoning_step.anchor.anchor.value,
                    "relations": [
                        current_reasoning_step.relation_selected.candidate.value
                    ],
                    "direction": (
                        current_reasoning_step.relation_selected.candidate.direction
                    ),
                }
            )

            if not retrieved_triples.success:
                raise ValueError(
                    f"Failed to retrieve triples for anchor entity {current_reasoning_step.anchor.anchor.value} and relations {current_reasoning_step.relation_selected.candidate.value}: {retrieved_triples.errors}"
                )

            # add hash to each triple
            for triple in retrieved_triples.results:
                triple.key = generate_4_digit_hash(
                    f"{triple.head.value}, {str(triple.edge)}, {triple.tail.value}"
                )

            # for each triple create a unique hash and store a dict representation
            current_reasoning_step.triples_retrieved = retrieved_triples.results
            # Add the entities at the other end of the retrieved triples as pending candidates.
            _add_retrieved_candidates(state, current_reasoning_step)

            content = "Retrieved Triples: \n" + str(current_reasoning_step.get_triples_retrieved())
            # Note different entities that share a name before the LLM reasons about them
            namesakes = _render_namesakes(state, current_reasoning_step)
            if namesakes:
                content += "\n" + namesakes
            state.append_message(SystemMessage(content=content))
            state.currentState = AgentState.RETRIEVE_TRIPLES
            return state

        def reasoning(state: RuntimeState) -> RuntimeState:
            """The LLM is invoked to reason about the knowledge it retrieved"""
            current_reasoning_step = state.reasoningSteps[-1]
            if current_reasoning_step.result is None:
                current_reasoning_step.result = ReasoningStepResultVerified()

            triples_retrieved = current_reasoning_step.triples_retrieved
            verified_result = current_reasoning_step.result
            verified_result.attempt += 1
             # Each attempt is verified on its own
            verified_result.valid = False
            verified_result.triples = []
            verified_result.invalid_keys = []

            # With a constraint list, each conclusion also names the constraint it checks
            has_constraints = bool(state.exploration.constraints)
            result_model = ConstrainedReasoningStepResult if has_constraints else ReasoningStepResult
            prompt = self.get_message_from_prompt_template(
                "perform_reasoning",
                {
                    "iteration": state.iteration,
                    "attempt": verified_result.attempt,
                    "allowed_keys": current_reasoning_step.get_keys_triples_retrieved(),
                    "constraint_rules": prompts.CONSTRAINT_RULES if has_constraints else "",
                    "schema": json.dumps(result_model.model_json_schema()),
                },
            )
            state.extend_messages(prompt)

            raw = None
            try:
                response = self.reasoning_llm.with_structured_output(
                    result_model, include_raw=True
                ).invoke(state.messages)
                raw = response["raw"]
                if response["parsing_error"] is not None:
                    raise response["parsing_error"]
                if response["parsed"] is None:
                    raise ValueError("No parsed reasoning step result.")
                verified_result.result = response["parsed"]
            except Exception as e:
                verified_result.valid = False
                # A cut-off answer needs different feedback than a schema error
                if _reached_output_limit(self.reasoning_llm, raw):
                    print("Failed to reason: output token limit reached")
                    feedback = (
                        "Your previous answer reached the output token limit before the JSON was complete. "
                        "Keep your reasoning short and write the JSON answer. "
                    )
                else:
                    print(f"Failed to reason: {e}")
                    feedback = (
                        f"While trying to generate a reasoning step your output did not match the schema ({type(e).__name__}). "
                        "Return every required field; use an empty list or null where a field does not apply. "
                    )
                state.append_message(
                    AIMessage(
                        content=feedback
                        + f"The only allowed keys in this step are {current_reasoning_step.get_keys_triples_retrieved()}. "
                        "If none of the triples are relevant, set keys to an empty list and discard_step to true."
                    )
                )
                # No valid attempt within the attempt limit: exploration ends here
                if verified_result.attempt >= self.max_attempts:
                    state.termination_reason = "reasoning_attempt_limit"
                return state

            triples_retrieved_dict = current_reasoning_step.get_dict_triples_retrieved()
            for key in verified_result.result.keys:
                # copy matching relations from the retrieved relations into relation_results.relations
                triple = triples_retrieved_dict.get(key, None)
                if triple is not None:
                    verified_result.triples.append(triple)
                else:
                    verified_result.invalid_keys.append(key)

            invalid_keys_str = ""
            if len(verified_result.invalid_keys) > 0:
                # If there are invalid triples, we set the reasoning step to invalid
                verified_result.valid = False
                invalid_keys_str = f" \nInvalid keys found: {verified_result.invalid_keys}. Please adjust your reasoning step."
                state.append_message(
                    AIMessage(
                        content=f"While trying to generate a reasoning step you used invalid keys {verified_result.invalid_keys}. "
                                f"The only allowed keys in this step are {current_reasoning_step.get_keys_triples_retrieved()}. " 
                                "Choose only from these keys. If none of the triples are relevant, "
                                "set keys to an empty list and discard_step to true."
                    )
                )
            else:
                # If all triples are valid, we set the reasoning step to valid
                verified_result.valid = True
                current_reasoning_step.discarded = verified_result.result.discard_step
                records = _record_step_conclusions(state, current_reasoning_step)
                n_verified = sum(r.verified for r in records)
                state.append_message(
                    AIMessage(
                        content=(
                            f"Result (Iteration {state.iteration}, Step 3, Attempt {verified_result.attempt}): "
                            f"\nValid: {verified_result.valid} "
                            f"\nSelected Triples: {[triple.get_tuple() for triple in verified_result.triples]} "
                            f"\nImplications: {verified_result.result.implications} "
                            f"\nConclusions: {len(records)} ({n_verified} verified) "
                            f"\nAction: {verified_result.result.action} "
                            f"\nNext Anchor: {verified_result.result.next_anchor} "
                            f"\nDiscard Step: {verified_result.result.discard_step}"
                        )
                    )
                )
            current_reasoning_step.finished = True

            # No valid attempt within the attempt limit: exploration ends here
            if not verified_result.valid and verified_result.attempt >= self.max_attempts:
                state.termination_reason = "reasoning_attempt_limit"
            return state

        def _route_reasoning_step(state: RuntimeState) -> str:
            """Send a valid attempt to cleanup; retry an invalid one until the attempt limit."""
            current_reasoning_step = state.reasoningSteps[-1]

            if current_reasoning_step.result.valid:
                return "cleanup"
            elif current_reasoning_step.result.attempt >= self.max_attempts:
                return "generate_answer"
            else:
                return "retrieve_triples"

        def cleanup(state: RuntimeState) -> RuntimeState:
            """Decide whether exploration continues and replace the message history with a summary."""
            # set global continue exploration flag and record why exploration stops
            current_reasoning_step = state.reasoningSteps[-1]
            if state.iteration >= self.max_reasoning_steps:
                state.continue_exploration = False
                state.termination_reason = "exploration_limit"
            elif current_reasoning_step.result.result.action == "stop":
                state.continue_exploration = False
                state.termination_reason = "model_stop"
            else:
                state.continue_exploration = True

            human_message_index = next(
                (
                    i
                    for i, message in enumerate(state.messages)
                    if isinstance(message, HumanMessage)
                ),
                None,
            )
            # remove all messages following the human message
            if human_message_index is not None:
                state.messages = state.messages[: human_message_index + 1]

            # create summary of the reasoning steps
            prompt = self.get_message_from_prompt_template(
                "summarize_reasoning",
                {
                    "number_of_steps": len(state.reasoningSteps),
                    "section_count": "seven" if state.exploration.constraints else "six",
                    "constraints_section": (
                        prompts.CONSTRAINTS_SECTION if state.exploration.constraints else ""
                    ),
                    "summary": _render_exploration_summary(
                        state, self.max_conclusion_lines, self.max_candidates_per_group
                    ),
                },
            )
            state.extend_messages(prompt)
            return state

        def _route_continue_exploration(state: RuntimeState) -> str:
            """Route the state based on the global continue exploration flag"""
            if state.continue_exploration is True:
                return "initialize_reasoning_step"
            else:
                return "generate_answer"

        def generate_answer(state: RuntimeState) -> RuntimeState:
            """Generate the final answer based on the reasoning steps and the question type"""
            if self._question_type == QuestionTypes.YES_NO:
                answer = FinalAnswerYesNo
                question_type_str = (
                    "The user request is a yes/no question. "
                    "Therefore please set the finalAnswer accordingly."
                )
            elif self._question_type == QuestionTypes.ENTITY_LIST:
                answer = FinalAnswerEntityList
                question_type_str = (
                    "The user request requires a list of entities. "
                    "Return entity names exactly as shown in the retrieved "
                    "knowledge graph information, including IDs when present. "
                    "Use null if the answer cannot be determined; use [] only "
                    "when the answer is known to be an empty set."
                )
                if self.complete_answer_qids:
                    question_type_str += (
                        " Format each entity as 'name (QID)', using the exact "
                        "Wikidata QID shown in the supplied triples. "
                        "Do not invent IDs."
                    )
            else:
                raise NotImplementedError(
                    f"Question type {self._question_type} is not implemented."
                )

            prompt = self.get_message_from_prompt_template(
                "create_final_answer",
                {
                    "user_request": state.question,
                    "schema": json.dumps(answer.model_json_schema()),
                    "reasoning_steps": _render_exploration_summary(
                        state, self.max_conclusion_lines, self.max_candidates_per_group
                    ),
                    "question_type_str": question_type_str,
                },
            )
            state.extend_messages(prompt)
            # Retry an unparseable final answer with feedback; if no attempt succeeds, the run fails as before
            for attempt in range(1, self.max_attempts + 1):
                response = self.reasoning_llm.with_structured_output(answer, include_raw=True).invoke(
                    state.messages
                )
                if response["parsing_error"] is None and response["parsed"] is not None:
                    result = response["parsed"]
                    break
                output_limit_reached = _reached_output_limit(self.reasoning_llm, response["raw"])
                self.logger.warning(
                    "Final answer parsing failed (attempt %s, output limit reached: %s): %s",
                    attempt,
                    output_limit_reached,
                    type(response["parsing_error"]).__name__,
                )
                if attempt >= self.max_attempts:
                    raise response["parsing_error"] or RuntimeError(
                        "Structured final answer returned neither a parsed result nor a parsing error."
                    )
                if output_limit_reached:
                    feedback = (
                        "Your previous answer reached the output token limit before the JSON was complete. "
                        "Keep your reasoning short and write the JSON answer."
                    )
                else:
                    feedback = (
                        f"Your previous answer did not match the schema ({type(response['parsing_error']).__name__}). "
                        "Return the final answer in the structured schema given above."
                    )
                state.append_message(HumanMessage(content=feedback))

            # Complete missing QIDs from entities used in the reasoning steps when enabled.
            if self.complete_answer_qids and isinstance(result, FinalAnswerEntityList):
                result.answer = _complete_entity_answer_qids(state, result.answer)

            state.append_message(AIMessage(content=result.model_dump_json()))
            state.finalAnswer = result
            return state

        def _complete_entity_answer_qids(
            state: RuntimeState,
            answers: Optional[List[str]],
        ) -> Optional[List[str]]:
            """Complete missing QIDs from the triples used in the final summary."""
            if not answers:
                return answers

            entity_pattern = re.compile(r"(.+?)\s*\((Q[1-9]\d*)\)")
            name_to_qids = {}

            def normalize_name(name: str) -> str:
                return " ".join(name.split()).casefold()

            for step in state.reasoningSteps:
                if (
                    not step.finished
                    or step.result is None
                    or not step.result.valid
                    or step.discarded
                ):
                    continue

                for triple in step.result.triples:
                    for entity in (triple.head, triple.tail):
                        match = entity_pattern.fullmatch(entity.value.strip())
                        if match is None:
                            continue

                        name, qid = match.groups()
                        normalized_name = normalize_name(name)
                        name_to_qids.setdefault(normalized_name, set()).add(qid)

            completed_answers = []
            for answer in answers:
                text = answer.strip()

                # Preserve answers that already contain a supported QID format.
                if (
                    re.fullmatch(r"Q[1-9]\d*", text)
                    or entity_pattern.fullmatch(text)
                ):
                    completed_answers.append(answer)
                    continue

                qids = name_to_qids.get(normalize_name(text), set())
                if len(qids) == 1:
                    qid = next(iter(qids))
                    completed_answers.append(f"{text} ({qid})")
                else:
                    # Preserve unmatched or ambiguous answers for evaluation.
                    completed_answers.append(answer)

            return completed_answers

        graph_builder = StateGraph(RuntimeState)

        # known entities
        graph_builder.add_node("extract_known_entities", extract_known_entities)

        # request decomposition
        graph_builder.add_node("decompose_request", decompose_request)

        # anchor
        graph_builder.add_node("initialize_reasoning_step", initialize_reasoning_step)
        graph_builder.add_node("prompt_select_anchor", prompt_select_anchor)
        graph_builder.add_node("select_anchor", select_anchor)

        # relations
        graph_builder.add_node("retrieve_relations", retrieve_relations)
        graph_builder.add_node("prompt_select_relation", prompt_select_relation)
        graph_builder.add_node("select_relation", select_relation)

        # triples and reasoning
        graph_builder.add_node("retrieve_triples", retrieve_triples)
        graph_builder.add_node("reasoning", reasoning)

        # continuation and cleanup
        graph_builder.add_node("cleanup", cleanup)
        graph_builder.add_node("generate_answer", generate_answer)

        # Connections
        graph_builder.add_edge(START, "extract_known_entities")
        graph_builder.add_edge("extract_known_entities", "decompose_request")
        graph_builder.add_edge("decompose_request", "initialize_reasoning_step")
        graph_builder.add_edge("initialize_reasoning_step", "prompt_select_anchor")
        graph_builder.add_edge("prompt_select_anchor", "select_anchor")
        graph_builder.add_conditional_edges(
            "select_anchor",
            _route_select_anchor,
            [
                "prompt_select_anchor",
                "retrieve_relations",
                "generate_answer",
            ],
        )
        graph_builder.add_conditional_edges(
            "retrieve_relations",
            _route_retrieve_relations,
            [
                "prompt_select_relation",
                "prompt_select_anchor",
            ],
        )
        graph_builder.add_edge("prompt_select_relation", "select_relation")
        graph_builder.add_conditional_edges(
            "select_relation",
            _route_select_relation,
            [
                "prompt_select_anchor",
                "prompt_select_relation",
                "retrieve_triples",
                "generate_answer",
            ],
        )

        graph_builder.add_edge("retrieve_triples", "reasoning")
        graph_builder.add_conditional_edges(
            "reasoning",
            _route_reasoning_step,
            [
                "cleanup",
                "retrieve_triples",
                "generate_answer",
            ],
        )
        graph_builder.add_conditional_edges(
            "cleanup",
            _route_continue_exploration,
            [
                "initialize_reasoning_step",
                "generate_answer",
            ],
        )

        graph_builder.add_edge("generate_answer", END)
        graph = graph_builder.compile()

        if draw is True:
            draw_graph(graph, path="kg_agent_graph.png")
        return graph

    def run_with_config(self, config: Dict[str, Any]) -> RuntimeState:
        self.load_configuration(config)

    def run(
        self,
        runnable_config: Optional[RunnableConfig] = None,
        *,
        verbose: bool = True,
    ) -> Optional[dict]:
        """Run the agent with optional callbacks, execution metadata and return final answer."""
        execution_config: RunnableConfig = {
            "recursion_limit": self.recursion_limit,
        }

        if runnable_config is not None:
            execution_config.update(runnable_config)

        events = self.graph.stream(
            self.initial_state,
            stream_mode="values",
            config=execution_config,
        )

        last_event = None
        final_state_dump = None

        for event in events:
            # Preserve state updates before filtering repeated messages.
            final_state = RuntimeState.model_validate(event)
            final_state_dump = final_state.model_dump()
            if isinstance(final_state.finalAnswer, (FinalAnswerYesNo, FinalAnswerEntityList),):
                final_state_dump["finalAnswer"] = (
                    final_state.finalAnswer.model_dump()
                )
            final_state_dump.pop("currentState")

            if not event["messages"]:
                # Skip when messages are empty
                continue

            if last_event is not None and "messages_full" in event:
                if event["messages_full"] == last_event["messages_full"]:
                    # Skip when the messages are the same as the last event
                    continue

            last_message: AnyMessage = event["messages"][-1]
            # if isinstance(last_message, SystemMessage):
            #     # Skip system messages
            #     continue
            # elif isinstance(last_message, AIMessage) and last_message.content == "":
            #     # Skip empty AI messages
            #     continue

            if verbose:
                print(
                    f"\n--------  MesssageType: "
                    f"{last_message.__class__.__name__} --------"
                )
                print(f"{last_message.content}")

            last_event = event

        return final_state_dump
