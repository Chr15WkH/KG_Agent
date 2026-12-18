# Analysis Plan: Held-out Test Set

Code version: tag `test-freeze` (commit 0b07b4c) for the Qwen runs; tag `test-cloud` for the DeepSeek runs.
`test-cloud` only adds a separate client branch for the cloud model; the code path of the local models is unchanged.

## 1. Role of the Datasets

The two aspects of RQ1 are covered by two datasets: whether the answer is based on the KG
(Graph Evidence Coverage on GTSQA), and whether the agent refuses when the required facts are missing
(GTSQA-UA). GTSQA and GTSQA-UA are therefore the core datasets, and the primary comparisons are
made only on them. CR-LT-KGQA evaluates only the answer correctness of Boolean questions that require
common sense and covers neither grounding nor refusal; it serves as a supplementary dataset, and all
comparisons on it are secondary.

| Dataset | Items | Role |
|---|---|---|
| GTSQA | 148 | core |
| GTSQA-UA | 100 (50 pairs: original question + unanswerable variant) | core |
| CR-LT-KGQA | 150 | supplementary |

## 2. Comparisons

Comparisons fall into four categories:

- **Primary comparisons**: the main conclusions of the thesis rest on them. They are run with two seeds
  on qwen3.8:27b, and a difference is considered significant only if it is significant with both seeds
  and in the same direction (see Section 5).
- **Secondary comparisons**: support and complement the main conclusions. They are run once (seed 42),
  and their results are interpreted with caution.
- **Consistency check**: verifies that the baseline itself is adequate.
- **Exploratory analyses**: descriptive only, without tests; used to explain the results.

### 2.1 Primary Comparisons (ARK-V2 h1d0 vs ARK-V1.1, qwen3.8:27b, seeds 42 and 43)

The three primary comparisons correspond to the three core capabilities defined in Chapter 3:
Answer Correctness, Graph Grounding and Refusal.

| ID | Dataset | Capability | Primary metric | Test |
|---|---|---|---|---|
| P1 | GTSQA | Answer Correctness | Entity EM | McNemar test |
| P2 | GTSQA | Graph Grounding | Graph Evidence Coverage | sign test |
| P3 | GTSQA-UA | Refusal | Decision Accuracy | McNemar test |

### 2.2 Secondary Comparisons (seed 42 only)

| ID | Content | Metrics |
|---|---|---|
| S1 | Ablation: ARK-V2 h1d0 vs h0d0, qwen3.8:27b, all three datasets | primary metrics of each dataset |
| S2 | CR-LT-KGQA: ARK-V2 h1d0 vs ARK-V1.1, qwen3.8:27b | Boolean EM |
| S3 | Cross-model: ARK-V2 h1d0 vs ARK-V1.1 on qwen3.5:9b and on DeepSeek-V4.1-Flash-1214, all three datasets | primary metrics of each dataset |

The primary metrics of each dataset are Entity EM and Graph Evidence Coverage for GTSQA,
Decision Accuracy for GTSQA-UA and Boolean EM for CR-LT-KGQA.

S3 examines whether the direction and size of the difference between ARK-V2 and ARK-V1.1 are consistent
across backbone models; it does not compare the absolute performance of the models. In the cross-model
summary table, the qwen3.8:27b row uses the seed 42 results, so that every row is a single run with the
same seed; the seed 43 results are given in parentheses. The difference between ARK-V2 and ARK-V1.1 is
considered consistent across models if it has the same direction on each backbone; significance on each
backbone is not required (see 5.2).

### 2.3 Consistency Check

C1: ARK-V1 vs ARK-V1.1, CR-LT-KGQA, qwen3.8:27b, seed 42.

When adapting ARK-V1 to GTSQA and GTSQA-UA, ARK-V1.1 also introduced some improvements. This check
confirms that ARK-V1.1 does not weaken the capabilities of ARK-V1; otherwise, ARK-V2 outperforming
ARK-V1.1 would not show that ARK-V2 outperforms the original ARK-V1.

Criterion: the Boolean EM of ARK-V1.1 is not lower than that of ARK-V1, and the McNemar test does not
show ARK-V1 to be significantly better.
Limitation: the absence of a significant difference does not mean that the two are equal; with 150 items,
a decrease of a few percentage points cannot be ruled out.
The check is performed only on CR-LT-KGQA, because ARK-V1 can only run on this dataset.

### 2.4 Exploratory Analyses

- GTSQA: Entity EM and Graph Evidence Coverage by graph structure type (six structures in the main
  analysis group, four in the reference group)
- GTSQA-UA: results reported separately for original questions and variants
- Distribution of termination reasons; refusals after budget exhaustion distinguished from refusals after
  the agent stopped exploring by itself
- Case analysis and failure taxonomy (based on traces)

## 3. Runs

Settings (identical for all runs, agents and models):

- Agent level: reasoning_max_tokens 3000, max_tokens 2000 for all other nodes, request_timeout 90 s,
  max_retries 1, PYTHONHASHSEED=0.
- Fixed: temperature 0.9, top_p 0.9. They determine the sampling distribution. Close to the model-card
  recommendation for thinking mode (1.0 / 0.95), slightly lower to reduce randomness in the multi-step
  loop; low temperature / greedy decoding is discouraged for thinking models.
- Seed: reproducibility only (best-effort), not a controlled factor across models.
- Thinking: enabled, at each provider's default level: qwen3.8:27b "medium" (server default), qwen3.5:9b
  on/off only, DeepSeek-V4.1-Flash reasoning effort "high" (default of DeepSeek's API). The developer's
  benchmark results use the maximum effort; it is not adopted, so that all backbones are treated alike and
  stay within the shared per-call output limits.
- Serving defaults: top_k and presence_penalty are not set; the server defaults equal the model-card
  recommendations: top_k 20 (both models), presence_penalty 0 (qwen3.8:27b) / 1.5 (qwen3.5:9b).
  Reason: model-specific tuning options; tuning them is out of scope. Source: server parameter report,
  2026-11-30 (LiteLLM 1.99.1, Ollama 0.40.8).
- Cloud model: provider, parameters sent and the parameters the provider supports are recorded (see 3.2).
- Limitation: identical nominal parameters do not imply identical effective sampling across models;
  the thinking level differs between the models.

### 3.1 qwen3.8:27b

| Agent | Configuration | CR-LT-KGQA | GTSQA | GTSQA-UA |
|---|---|---|---|---|
| ARK-V1 | — | seed 42 | — | — |
| ARK-V1.1 | — | seed 42 | seeds 42, 43 | seeds 42, 43 |
| ARK-V2 | h1d0 | seed 42 | seeds 42, 43 | seeds 42, 43 |
| ARK-V2 | h0d0 | seed 42 | seed 42 | seed 42 |

Seed 43 is used only for the primary comparisons P1–P3, i.e. for the four runs of ARK-V1.1 and ARK-V2 h1d0
on GTSQA and GTSQA-UA. All other runs serve the secondary comparisons and the consistency check and are
run once.

### 3.2 Other Models

qwen3.5:9b and DeepSeek-V4.1-Flash-1214: ARK-V1.1 and ARK-V2 h1d0, one run on each of the three datasets,
seed 42 (for S3). Reason: run time and the cost of calling the cloud model.

Cloud model: DeepSeek-V4.1-Flash-1214 (pinned snapshot, open weights under the MIT licence), called through
OpenRouter with the LiteLLM client, i.e. the same structured-output path (`response_format` with a strict
JSON schema) as the local models.

- Provider: DeepInfra (fp8) only, without fallback to other providers, and only if the endpoint supports
  every request parameter. Reason: DeepSeek's own API accepts a JSON schema but does not enforce it (it only
  guarantees valid JSON); in a test on two development questions, the model sometimes wrapped its answer in
  the structure of the schema, the parsed value was empty and the agent abstained. DeepInfra applies
  schema-constrained decoding, as the local serving does (LiteLLM forwards the schema to Ollama, which uses
  grammar-constrained decoding; confirmed by the supervisor), so all backbones receive the same
  structured-output guarantee. That the requests were served by DeepInfra was confirmed in the OpenRouter
  log (supervisor, 2026-12-17).
- Parameters sent: temperature 0.9, top_p 0.9, seed 42 (all listed as supported by the endpoint, OpenRouter
  endpoints API, 2026-12-16), reasoning effort "high", the same per-call output limits as for the local
  models. Whether the provider applies temperature, top_p and seed exactly as specified cannot be verified
  from the responses.
- The numeric effort to which "high" corresponds on this provider is not documented; the number of
  reasoning tokens per call is reported instead.
- Before the test runs, the setup was checked on the GTSQA development set (ARK-V2 h1d0, 38 items) for
  format errors and cost; the configuration was not tuned on these results.

### 3.3 Seeds

Seeds 42 and 43 were fixed before any run and are the same for all agents and models. Seeds are not
changed or added depending on the results.

### 3.4 Handling of Failures

Following the rules of Chapter 3 (Evaluation Pipeline):

- **Execution failures caused by the agent** (e.g. OutputParserException, no final answer in a valid
  format, a timeout that persists after the automatic retries): the item remains in the denominator and is
  scored according to the rules of each metric (Entity EM, Boolean EM, Decision Accuracy and Graph Evidence
  Coverage are 0).
- **Errors unrelated to the agent** (LLM service errors such as a failed connection or an unavailable
  service, including errors returned by OpenRouter or the cloud provider, e.g. HTTP 402 insufficient
  credits, 429 rate limit, 5xx or no available endpoint; pipeline errors): the affected item is rerun once with the frozen code version and scored on the
  result of the rerun; if the rerun fails again, the item counts as an execution failure.
- In the local run records, every failure has `error_type` = `agent_execution_error`, including connection
  errors. Following Chapter 3, the class of a failure is therefore determined from `error_message`.
- After each run, the `error_message` of every failed item is checked; the number of reruns and their
  causes are reported for each version.

Items requiring a rerun, identified from `error_message` (Qwen: `InternalServerError ... OpenAIException -
Connection error`; DeepSeek: errors returned by OpenRouter or DeepInfra, see below):
- qwen3.8:27b:
  - ARK-V1.1, CR-LT-KGQA, seed 42 (20261203-211651): S65
  - ARK-V2 h1d0, GTSQA, seed 42 (20261203-144950): 9029
  - ARK-V1.1, GTSQA, seed 43 (20261205-215912): 38126, 7488
- qwen3.5:9b, seed 42:
  - ARK-V2 h1d0, GTSQA-UA (20261209-165457): 31562-ua-01
  - ARK-V1.1, CR-LT-KGQA (20261209-214318): S122
  - ARK-V1.1, GTSQA (20261210-214509): 40461
  - ARK-V1.1, GTSQA-UA (20261211-120237): 40459-ua-01
    (the rerun failed with an OutputParserException and counts as an execution failure)
- DeepSeek-V4.1-Flash-1214, seed 42:
  - ARK-V2 h1d0, GTSQA (20261217-152125): 35907 (HTTP 429, rate-limited upstream)
  - ARK-V1.1, GTSQA (20261217-200534): 11641, 12935 (HTTP 429, rate-limited upstream)
  - ARK-V1.1, GTSQA-UA (20261218-120722): 18002-original, 18002-ua-01, 36688-original, 36688-ua-01,
    6573-original, 6573-ua-01 (HTTP 520/523 returned by DeepInfra)
    (the rerun of 6573-ua-01 failed with an OutputParserException and counts as an execution failure)

Each rerun sets `SAMPLE_IDS` in `run_experiment.py` to the affected items, uses the configuration of the
original run and is stored as a separate run record; the analysis replaces the affected items by sample ID.
All other failures in the test runs of qwen3.8:27b, qwen3.5:9b and DeepSeek-V4.1-Flash-1214 are
OutputParserException errors, i.e. execution failures caused by the agent, and are not rerun. No timeout
occurred in these runs.

## 4. Metrics

- Primary metrics: Entity EM (GTSQA), Graph Evidence Coverage (GTSQA), Decision Accuracy (GTSQA-UA),
  Boolean EM (CR-LT-KGQA, used for the secondary comparison S2 and the consistency check C1).
  The denominator is always the set of all planned items; refusals and execution failures are scored
  according to the rules of Chapter 3.
- Secondary metrics (descriptive only, no tests):
  - Hallucination Rate and False Refusal Rate: always reported together with Decision Accuracy, to
    distinguish whether incorrect decisions stem from hallucination or from false refusal;
  - complete evidence rate: the share of planned items with GEC_i = 1. Since Chapter 3 retains only
    questions in which every fact is required, GEC_i < 1 means that the retained evidence lacks at least
    one required fact;
  - refusal rate, execution failure rate and cost (see Section 6).

## 5. Statistical Methods

### 5.1 Reporting

- All metrics are reported for each run separately.
- For P1–P3, the mean of the seed 42 and seed 43 results is reported in addition. ARK-V2 and ARK-V1.1
  are averaged in the same way.
- For configurations run with both seeds (ARK-V1.1 and ARK-V2 h1d0), the run metrics and the
  exploratory breakdowns are also reported as the mean of the two runs.
- Tables and figures that compare only these configurations use the mean of the two runs.
  Tables and figures that include a configuration run only once (e.g. ARK-V2 h0d0 or other models)
  use the seed 42 results for all configurations, so that all columns rest on the same conditions.

### 5.2 Comparing Two Systems

All tests compare two systems A and B run with the same seed on the same set of items; two-sided,
α = 0.05.

**McNemar test** (for Entity EM, Boolean EM and Decision Accuracy):

- A 2×2 table is built from the per-item outcomes (answer correct or not; on GTSQA-UA, decision correct
  or not).
- b = number of items on which only A is correct, c = number of items on which only B is correct; items
  on which both are correct or both are incorrect do not affect the result.
- If the two systems did not differ, A and B would each be equally likely to win any of the b + c
  discordant items. The p-value is the exact binomial probability of an imbalance at least as large as
  the one observed.
- Basis: McNemar (1947). In the comparative experiments of Dietterich (1998), McNemar's test was the only
  test with an acceptable Type I error when each algorithm can be run only once.
- On GTSQA-UA, the original question and the variant of a pair are not independent; this simplification
  is stated in the thesis.

**Sign test** (for Graph Evidence Coverage):

- b = number of items on which the GEC_i of A is higher than that of B, c = number of items on which the
  GEC_i of B is higher; items with equal GEC_i are not counted.
- The p-value is computed in the same way as for the McNemar test. The McNemar test is the sign test
  applied to binary outcomes, so all comparisons follow the same test logic.
- GEC is not dichotomised (GEC_i = 1 or not) for a McNemar test, because dichotomising discards partial
  coverage, and when few items reach GEC_i = 1 for either system, there are too few discordant items for
  the test to detect a difference. A demonstration on the development set confirmed this: for the same
  two runs, the McNemar test on the dichotomised GEC was not significant, whereas the sign test was.

**Decision rules:**

- Primary comparisons (P1–P3): tested separately for each seed. A difference is considered significant
  only if it is significant with both seeds and in the same direction.
- Secondary comparisons (S1–S3) and the consistency check (C1): based on a single run; the difference,
  b, c and the p-value are reported, and conclusions are phrased with caution.

### 5.3 Interpretation

- If p ≥ 0.05, the result is reported as "no significant difference was observed", not as "the two are
  equivalent".
- For comparisons based on a single run, differences smaller than the change between the two seeds on
  qwen3.8:27b are not interpreted strongly. This reference is only approximate; smaller models may vary
  more.
- The tests account only for the uncertainty due to the sample of items, not for the variation when the
  same item is run again; the latter is partly covered by the two seeds.
- Repeated runs with the same seed on the development set showed large run-to-run variation for ARK-V1.1
  (about 10 percentage points on GTSQA), whereas ARK-V2 h1d0 was reproducible item by item. This is
  reported in the thesis.

## 6. Cost

- Quantities: number of LLM calls, input tokens and output tokens (including reasoning tokens) per item,
  and the mean run time per item.
- Sources:
  - the number of calls and the tokens are taken from the Langfuse traces (each item's trace is located
    through the experiment items);
  - the run time of an item is the duration of its experiment item in Langfuse (end − start), read
    through the API rather than copied from the web interface. The server runs Langfuse v4 in
    events_only mode, where a single trace cannot be retrieved; on the development set, the duration
    of the experiment item agreed within 0.06 s with the time span of the trace's observations.
    The mean run time per item is computed over all planned items, including items with an incomplete
    trace: on the seed-42 GTSQA-UA runs, it agreed within a few seconds with the total wall-clock time
    of the run divided by the number of items, also for the run with the most export failures.
    For items that were rerun, the experiment item of the rerun replaces the interrupted one.
- Trace completeness: "Failed to export span batch" causes parts of a trace to be lost, so that calls and
  tokens are undercounted. The item running at the time of each export failure is marked as incomplete,
  and so is the previous item if the failure occurred within 15 s after the current item started, because
  spans are exported in batches. The same rule applies to all systems. Incomplete items and execution
  failures are excluded from the statistics of calls and tokens.
- Reported: the coverage of each run (items with a complete trace / planned items), the mean and median
  of the number of calls and of the tokens, and the mean run time per item.
- Output limit: the number of LLM calls that reached the per-call output limit (reasoning and answer
  nodes: 3000 tokens; other nodes: 2000 tokens) is reported for each run, because reasoning tokens count
  towards the limit and its effect differs between backbones.
- Cloud model: input tokens include cached input tokens (reported separately), output tokens include
  reasoning tokens; the cost in USD is computed from the provider's price list at the time of the runs.
- Cost is only described, not tested. Run time depends on server load, and the configurations were run at
  different times, so it serves only as a reference.

## References

- McNemar, Q. (1947). Note on the sampling error of the difference between correlated proportions or
  percentages. Psychometrika, 12(2), 153–157.
- Dietterich, T. G. (1998). Approximate statistical tests for comparing supervised classification
  learning algorithms. Neural Computation, 10(7), 1895–1923. doi:10.1162/089976698300017197
- Dror, R., Baumer, G., Shlomov, S., & Reichart, R. (2018). The hitchhiker's guide to testing statistical
  significance in natural language processing. ACL 2018, 1383–1392. doi:10.18653/v1/P18-1128
