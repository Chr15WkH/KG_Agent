# Cost extraction diagnostics: test split

## Runs

| run | record | experiment found (id = run id) | items | mapped via | duplicates | unmapped | export-flagged items |
|---|---|---|---|---|---|---|---|
| v2-h1d0 qwen3.8:27b crlt seed42 | 20261202-174626_ark_v2-h1d0-qwen3.8_27b-crlt-test-bool_em-150items.json | f71bbd85e94edb1a (name matches) | 150 | {'sample ID': 150} |  |  | S20 S21 S31 S69 |
| v2-h1d0 qwen3.8:27b gtsqa seed42 | 20261203-144950_ark_v2-h1d0-qwen3.8_27b-gtsqa-test-entity_em+grounding-148items.json | 12867a81f39b4b4f (name matches) | 148 | {'prefixed ID': 148} |  |  |  |
| v2-h1d0 qwen3.8:27b gtsqa seed42 | 20261206-142504_ark_v2-h1d0-qwen3.8_27b-gtsqa-test-manual-entity_em+grounding-1items.json | 10db8923be2ae463 (name matches) | 1 | {'prefixed ID': 1} |  |  |  |
| v2-h1d0 qwen3.8:27b gtsqa_ua seed42 | 20261203-174825_ark_v2-h1d0-qwen3.8_27b-gtsqa_ua-test-refusal-100items.json | 272a00b9a38b356f (name matches) | 100 | {'prefixed ID': 100} |  |  |  |
| v1 qwen3.8:27b crlt seed42 | 20261203-203143_ark_v1-qwen3.8_27b-crlt-test-bool_em-150items.json | a59a617bc8fe1006 (name matches) | 150 | {'sample ID': 150} |  |  |  |
| v1.1 qwen3.8:27b crlt seed42 | 20261203-211651_ark_v1_1-qwen3.8_27b-crlt-test-bool_em-150items.json | c9319db84b14f6af (name matches) | 150 | {'sample ID': 150} |  |  |  |
| v1.1 qwen3.8:27b crlt seed42 | 20261206-143119_ark_v1_1-qwen3.8_27b-crlt-test-manual-bool_em-1items.json | 31ece96179752b6e (name matches) | 1 | {'sample ID': 1} |  |  |  |
| v1.1 qwen3.8:27b gtsqa seed42 | 20261203-222030_ark_v1_1-qwen3.8_27b-gtsqa-test-entity_em+grounding-148items.json | 520229569d3c1106 (name matches) | 148 | {'prefixed ID': 148} |  |  |  |
| v1.1 qwen3.8:27b gtsqa_ua seed42 | 20261204-194114_ark_v1_1-qwen3.8_27b-gtsqa_ua-test-refusal-100items.json | 2e8cef642eac57af (name matches) | 99 | {'prefixed ID': 99} |  |  | 6642-original 6642-ua-01 |
| v2-h0d0 qwen3.8:27b crlt seed42 | 20261204-211029_ark_v2-h0d0-qwen3.8_27b-crlt-test-bool_em-150items.json | 8b9b708393de9b05 (name matches) | 150 | {'sample ID': 150} |  |  |  |
| v2-h0d0 qwen3.8:27b gtsqa seed42 | 20261204-221331_ark_v2-h0d0-qwen3.8_27b-gtsqa-test-entity_em+grounding-148items.json | 364aff50dbf094e3 (name matches) | 147 | {'prefixed ID': 147} |  |  | 24518 35031 35462 |
| v2-h0d0 qwen3.8:27b gtsqa_ua seed42 | 20261205-103623_ark_v2-h0d0-qwen3.8_27b-gtsqa_ua-test-refusal-100items.json | fc1e0c66a8835126 (name matches) | 99 | {'prefixed ID': 99} |  |  | 40459-original 40459-ua-01 9239-original |
| v2-h1d0 qwen3.8:27b gtsqa seed43 | 20261205-154904_ark_v2-h1d0-qwen3.8_27b-gtsqa-test-entity_em+grounding-148items.json | 88c725808cc114ab (name matches) | 146 | {'prefixed ID': 146} |  |  | 32049 33769 34486 35031 35462 37697 40459 41148 41660 6586 |
| v2-h1d0 qwen3.8:27b gtsqa_ua seed43 | 20261205-190326_ark_v2-h1d0-qwen3.8_27b-gtsqa_ua-test-refusal-100items.json | 03249872f303c817 (name matches) | 99 | {'prefixed ID': 99} |  |  | 23537-original 34486-original 34486-ua-01 40459-ua-01 41302-original 41660-ua-01 6642-ua-01 |
| v1.1 qwen3.8:27b gtsqa seed43 | 20261205-215912_ark_v1_1-qwen3.8_27b-gtsqa-test-entity_em+grounding-148items.json | 37c146a189f7993c (name matches) | 147 | {'prefixed ID': 147} |  |  | 33782 34638 35031 35462 40459 |
| v1.1 qwen3.8:27b gtsqa seed43 | 20261206-143417_ark_v1_1-qwen3.8_27b-gtsqa-test-manual-entity_em+grounding-2items.json | 78261bfa8532d853 (name matches) | 2 | {'prefixed ID': 2} |  |  |  |
| v1.1 qwen3.8:27b gtsqa_ua seed43 | 20261206-113951_ark_v1_1-qwen3.8_27b-gtsqa_ua-test-refusal-100items.json | 14264b3f39b09875 (name matches) | 100 | {'prefixed ID': 100} |  |  |  |
| v1.1 qwen3.5:9b crlt seed42 | 20261209-214318_ark_v1_1-qwen3.5_9b-crlt-test-bool_em-150items.json | 9a1ea5f450adbd00 (name matches) | 150 | {'sample ID': 150} |  |  |  |
| v1.1 qwen3.5:9b crlt seed42 | 20261211-140513_ark_v1_1-qwen3.5_9b-crlt-test-manual-bool_em-1items.json | c560aaa62f0141ce (name matches) | 1 | {'sample ID': 1} |  |  |  |
| v1.1 qwen3.5:9b gtsqa seed42 | 20261210-214509_ark_v1_1-qwen3.5_9b-gtsqa-test-entity_em+grounding-148items.json | d41bc9218e771603 (name matches) | 146 | {'prefixed ID': 146} |  |  | 33782 35031 35462 6642 8509 |
| v1.1 qwen3.5:9b gtsqa seed42 | 20261211-140704_ark_v1_1-qwen3.5_9b-gtsqa-test-manual-entity_em+grounding-1items.json | 8dbfe6eecd17550e (name matches) | 1 | {'prefixed ID': 1} |  |  |  |
| v1.1 qwen3.5:9b gtsqa_ua seed42 | 20261211-120237_ark_v1_1-qwen3.5_9b-gtsqa_ua-test-refusal-100items.json | e5f3dfac97e8fa42 (name matches) | 98 | {'prefixed ID': 98} |  |  | 23537-original 6642-original 6642-ua-01 |
| v1.1 qwen3.5:9b gtsqa_ua seed42 | 20261211-141736_ark_v1_1-qwen3.5_9b-gtsqa_ua-test-manual-refusal-1items.json | NOT FOUND | 0 (248 of other experiments dropped) | {} |  |  |  |
| v2-h1d0 qwen3.5:9b crlt seed42 | 20261209-125521_ark_v2-h1d0-qwen3.5_9b-crlt-test-bool_em-150items.json | 2470b2f68c3ee740 (name matches) | 150 | {'sample ID': 150} |  |  |  |
| v2-h1d0 qwen3.5:9b gtsqa seed42 | 20261208-193918_ark_v2-h1d0-qwen3.5_9b-gtsqa-test-entity_em+grounding-148items.json | 418c1bdbe581fc82 (name matches) | 148 | {'prefixed ID': 148} |  |  |  |
| v2-h1d0 qwen3.5:9b gtsqa_ua seed42 | 20261209-165457_ark_v2-h1d0-qwen3.5_9b-gtsqa_ua-test-refusal-100items.json | 621433d0a0dcbf60 (name matches) | 100 | {'prefixed ID': 100} |  |  |  |
| v2-h1d0 qwen3.5:9b gtsqa_ua seed42 | 20261211-135807_ark_v2-h1d0-qwen3.5_9b-gtsqa_ua-test-manual-refusal-1items.json | 1eb2bb455971d99a (name matches) | 1 | {'prefixed ID': 1} |  |  |  |

## Usage keys of GENERATION observations

{"input": 29231, "output": 29231, "total": 29231}

## Names of generation observations by system

- v2-h1d0: {"ChatLiteLLM": 14960}
- v1: {"ChatLiteLLM": 737}
- v1.1: {"ChatLiteLLM": 9183}
- v2-h0d0: {"ChatLiteLLM": 4351}

## Names of span observations by system

- v2-h1d0: {"RunnableSequence": 28614, "RunnableLambda": 28110, "ChatPromptTemplate": 18497, "PydanticOutputParser": 14960, "RunnableParallel<parsed,parsing_error>": 13654, "RunnableAssign<parsed,parsing_error>": 13654, "RunnableWithFallbacks": 13654, "RunnableParallel<raw>": 13654, "prompt_select_anchor": 4524, "_route_select_anchor": 4521, "select_anchor": 4521, "_route_select_relation": 4240, "select_relation": 4240, "prompt_select_relation": 4234, "entities_exist": 4219, "_route_retrieve_relations": 3883, "get_edges": 3883, "retrieve_relations": 3883, "get_triples": 3799, "retrieve_triples": 3799, "_route_reasoning_step": 3793, "reasoning": 3793, "relations_exist": 3712, "initialize_reasoning_step": 3636, "cleanup": 3598}
- v1: {"ChatPromptTemplate": 921, "PydanticOutputParser": 737, "RunnableSequence": 737, "_route_select_anchor": 216, "entities_exist": 216, "select_anchor": 216, "prompt_select_anchor": 215, "_route_retrieve_relations": 189, "retrieve_relations": 189, "get_edges": 189, "_route_select_relation": 186, "relations_exist": 186, "select_relation": 186, "prompt_select_relation": 186, "_route_continue_exploration": 185, "cleanup": 185, "_route_reasoning_step": 185, "reasoning": 185, "get_triples": 185, "retrieve_triples": 185, "initialize_reasoning_step": 185, "generate_answer": 150, "ark_v1": 150, "experiment-item-run": 150, "experiment-item-task": 150}
- v1.1: {"RunnableSequence": 11494, "ChatPromptTemplate": 11268, "PydanticOutputParser": 9183, "RunnableLambda": 4719, "select_anchor": 3909, "prompt_select_anchor": 3906, "_route_select_anchor": 3678, "entities_exist": 3678, "initialize_reasoning_step": 2337, "_route_select_relation": 2311, "RunnableParallel<parsed,parsing_error>": 2311, "RunnableAssign<parsed,parsing_error>": 2311, "RunnableWithFallbacks": 2311, "RunnableParallel<raw>": 2311, "select_relation": 2311, "prompt_select_relation": 2310, "_route_retrieve_relations": 2201, "get_edges": 2201, "retrieve_relations": 2201, "get_triples": 2158, "retrieve_triples": 2158, "_route_reasoning_step": 2157, "reasoning": 2156, "relations_exist": 2114, "_route_continue_exploration": 2089}
- v2-h0d0: {"RunnableLambda": 8729, "RunnableSequence": 8702, "ChatPromptTemplate": 5457, "PydanticOutputParser": 4351, "RunnableAssign<parsed,parsing_error>": 4351, "RunnableParallel<parsed,parsing_error>": 4351, "RunnableWithFallbacks": 4351, "RunnableParallel<raw>": 4351, "_route_select_anchor": 1602, "select_anchor": 1602, "prompt_select_anchor": 1601, "entities_exist": 1597, "_route_select_relation": 1229, "select_relation": 1229, "prompt_select_relation": 1229, "_route_retrieve_relations": 1222, "get_edges": 1222, "retrieve_relations": 1222, "get_triples": 1125, "retrieve_triples": 1125, "_route_reasoning_step": 1124, "reasoning": 1124, "initialize_reasoning_step": 1121, "relations_exist": 1109, "_route_continue_exploration": 1106}

## LLM calls versus local steps (complete items only)

Items without execution failure, with a trace and without an export-failure flag.

- v1 crlt: steps=None calls=10: 5, steps=None calls=13: 1, steps=None calls=14: 1, steps=None calls=4: 112, steps=None calls=5: 3, steps=None calls=6: 5, steps=None calls=7: 13, steps=None calls=8: 4, steps=None calls=9: 4
- v1.1 crlt: steps=None calls=10: 16, steps=None calls=11: 3, steps=None calls=12: 2, steps=None calls=13: 4, steps=None calls=14: 1, steps=None calls=16: 2, steps=None calls=19: 1, steps=None calls=20: 1, steps=None calls=29: 1, steps=None calls=4: 119, steps=None calls=5: 11, steps=None calls=6: 1, steps=None calls=7: 48, steps=None calls=8: 6, steps=None calls=9: 2
- v1.1 gtsqa: steps=None calls=10: 1, steps=None calls=11: 6, steps=None calls=12: 25, steps=None calls=13: 36, steps=None calls=14: 4, steps=None calls=15: 10, steps=None calls=16: 21, steps=None calls=17: 31, steps=None calls=18: 4, steps=None calls=19: 2, steps=None calls=20: 8, steps=None calls=21: 3, steps=None calls=22: 1, steps=None calls=23: 2, steps=None calls=26: 1, steps=None calls=28: 1, steps=None calls=30: 3, steps=None calls=31: 1, steps=None calls=33: 1, steps=None calls=5: 102, steps=None calls=6: 2, steps=None calls=7: 4, steps=None calls=8: 20, steps=None calls=9: 40
- v1.1 gtsqa_ua: steps=None calls=10: 3, steps=None calls=11: 6, steps=None calls=12: 15, steps=None calls=13: 12, steps=None calls=14: 4, steps=None calls=15: 8, steps=None calls=16: 9, steps=None calls=17: 9, steps=None calls=18: 3, steps=None calls=19: 3, steps=None calls=20: 3, steps=None calls=21: 2, steps=None calls=23: 1, steps=None calls=24: 1, steps=None calls=25: 1, steps=None calls=28: 1, steps=None calls=30: 1, steps=None calls=31: 1, steps=None calls=5: 85, steps=None calls=6: 2, steps=None calls=7: 8, steps=None calls=8: 12, steps=None calls=9: 29
- v2-h0d0 crlt: steps=1 calls=4: 85, steps=1 calls=5: 9, steps=2 calls=10: 1, steps=2 calls=7: 28, steps=2 calls=8: 5, steps=3 calls=10: 13, steps=3 calls=11: 2, steps=3 calls=15: 1, steps=3 calls=16: 1, steps=4 calls=13: 2, steps=4 calls=15: 2, steps=5 calls=16: 1
- v2-h0d0 gtsqa: steps=1 calls=5: 14, steps=2 calls=11: 1, steps=2 calls=15: 1, steps=2 calls=8: 22, steps=2 calls=9: 6, steps=3 calls=11: 15, steps=3 calls=12: 4, steps=3 calls=13: 1, steps=3 calls=16: 1, steps=3 calls=17: 2, steps=3 calls=18: 2, steps=4 calls=14: 23, steps=4 calls=15: 21, steps=4 calls=16: 4, steps=4 calls=17: 1, steps=4 calls=20: 1, steps=4 calls=23: 1, steps=5 calls=17: 3, steps=5 calls=18: 1, steps=5 calls=20: 1, steps=5 calls=21: 2, steps=6 calls=20: 2, steps=6 calls=21: 1, steps=6 calls=23: 1, steps=7 calls=24: 1, steps=7 calls=25: 1, steps=7 calls=26: 1, steps=7 calls=27: 1, steps=8 calls=26: 3, steps=8 calls=27: 4, steps=8 calls=28: 1, steps=8 calls=29: 1, steps=8 calls=32: 1
- v2-h0d0 gtsqa_ua: steps=1 calls=5: 14, steps=1 calls=8: 1, steps=2 calls=11: 1, steps=2 calls=13: 1, steps=2 calls=15: 1, steps=2 calls=8: 7, steps=2 calls=9: 3, steps=3 calls=11: 13, steps=3 calls=12: 6, steps=3 calls=13: 2, steps=3 calls=16: 1, steps=4 calls=14: 13, steps=4 calls=15: 6, steps=4 calls=16: 1, steps=4 calls=17: 1, steps=4 calls=20: 1, steps=4 calls=21: 1, steps=5 calls=17: 1, steps=5 calls=18: 1, steps=5 calls=20: 1, steps=5 calls=21: 2, steps=5 calls=24: 1, steps=5 calls=26: 1, steps=5 calls=36: 1, steps=6 calls=20: 2, steps=6 calls=22: 1, steps=6 calls=23: 1, steps=6 calls=24: 2, steps=6 calls=27: 1, steps=7 calls=26: 1, steps=7 calls=29: 1, steps=8 calls=26: 2, steps=8 calls=28: 2, steps=8 calls=31: 2, steps=8 calls=35: 1
- v2-h1d0 crlt: steps=1 calls=5: 46, steps=1 calls=6: 65, steps=1 calls=7: 17, steps=1 calls=8: 5, steps=1 calls=9: 2, steps=2 calls=10: 16, steps=2 calls=11: 6, steps=2 calls=12: 3, steps=2 calls=13: 1, steps=2 calls=16: 1, steps=2 calls=8: 28, steps=2 calls=9: 28, steps=3 calls=11: 10, steps=3 calls=12: 6, steps=3 calls=13: 8, steps=3 calls=14: 4, steps=3 calls=15: 1, steps=3 calls=16: 4, steps=3 calls=18: 1, steps=4 calls=14: 4, steps=4 calls=15: 2, steps=4 calls=16: 2, steps=4 calls=17: 3, steps=4 calls=18: 2, steps=4 calls=19: 1, steps=5 calls=17: 2, steps=5 calls=18: 1, steps=5 calls=23: 1, steps=5 calls=26: 1, steps=5 calls=28: 1, steps=6 calls=23: 2, steps=6 calls=27: 1, steps=6 calls=30: 1, steps=7 calls=28: 1, steps=7 calls=41: 1, steps=8 calls=27: 1, steps=8 calls=28: 1, steps=8 calls=29: 1, steps=8 calls=30: 1, steps=8 calls=32: 1, steps=8 calls=33: 2, steps=8 calls=34: 3, steps=8 calls=35: 2, steps=8 calls=36: 3, steps=8 calls=38: 1, steps=8 calls=44: 1, steps=8 calls=45: 1
- v2-h1d0 gtsqa: steps=1 calls=5: 45, steps=1 calls=6: 12, steps=1 calls=7: 5, steps=1 calls=8: 1, steps=2 calls=10: 7, steps=2 calls=12: 1, steps=2 calls=15: 2, steps=2 calls=8: 61, steps=2 calls=9: 16, steps=3 calls=11: 40, steps=3 calls=12: 8, steps=3 calls=13: 6, steps=3 calls=14: 1, steps=3 calls=15: 2, steps=3 calls=17: 1, steps=3 calls=19: 1, steps=4 calls=14: 71, steps=4 calls=15: 11, steps=4 calls=16: 7, steps=4 calls=17: 4, steps=4 calls=18: 3, steps=4 calls=20: 1, steps=4 calls=23: 1, steps=4 calls=24: 1, steps=5 calls=17: 15, steps=5 calls=18: 11, steps=5 calls=19: 2, steps=5 calls=20: 1, steps=5 calls=21: 4, steps=5 calls=22: 1, steps=5 calls=24: 1, steps=5 calls=25: 3, steps=5 calls=27: 1, steps=5 calls=30: 1, steps=6 calls=20: 6, steps=6 calls=21: 3, steps=6 calls=22: 2, steps=6 calls=23: 3, steps=6 calls=24: 4, steps=7 calls=24: 1, steps=7 calls=28: 2, steps=7 calls=31: 1, steps=7 calls=36: 2, steps=8 calls=26: 2, steps=8 calls=27: 9, steps=8 calls=28: 10, steps=8 calls=29: 8, steps=8 calls=30: 6, steps=8 calls=31: 5, steps=8 calls=32: 4, steps=8 calls=33: 6, steps=8 calls=34: 2, steps=8 calls=35: 2, steps=8 calls=36: 1, steps=8 calls=38: 2, steps=8 calls=40: 2, steps=8 calls=44: 1, steps=8 calls=46: 1
- v2-h1d0 gtsqa_ua: steps=1 calls=5: 36, steps=1 calls=6: 7, steps=1 calls=7: 1, steps=2 calls=10: 7, steps=2 calls=11: 3, steps=2 calls=12: 1, steps=2 calls=14: 1, steps=2 calls=15: 2, steps=2 calls=8: 27, steps=2 calls=9: 5, steps=3 calls=11: 25, steps=3 calls=12: 1, steps=3 calls=13: 4, steps=3 calls=14: 2, steps=3 calls=15: 3, steps=3 calls=16: 2, steps=3 calls=19: 1, steps=4 calls=14: 31, steps=4 calls=15: 3, steps=4 calls=16: 8, steps=4 calls=18: 1, steps=4 calls=19: 3, steps=4 calls=20: 4, steps=4 calls=21: 2, steps=4 calls=23: 3, steps=5 calls=17: 6, steps=5 calls=19: 1, steps=5 calls=20: 3, steps=5 calls=21: 4, steps=5 calls=23: 2, steps=5 calls=25: 1, steps=5 calls=28: 2, steps=5 calls=29: 1, steps=6 calls=20: 1, steps=6 calls=21: 2, steps=6 calls=22: 3, steps=6 calls=23: 3, steps=6 calls=24: 1, steps=6 calls=25: 1, steps=6 calls=26: 1, steps=6 calls=27: 1, steps=6 calls=29: 1, steps=7 calls=24: 1, steps=7 calls=25: 3, steps=7 calls=26: 1, steps=7 calls=27: 1, steps=7 calls=28: 1, steps=7 calls=29: 1, steps=7 calls=34: 1, steps=7 calls=35: 1, steps=8 calls=26: 7, steps=8 calls=27: 2, steps=8 calls=28: 6, steps=8 calls=29: 8, steps=8 calls=30: 9, steps=8 calls=31: 9, steps=8 calls=32: 7, steps=8 calls=33: 6, steps=8 calls=34: 2, steps=8 calls=35: 1, steps=8 calls=36: 5, steps=8 calls=38: 3, steps=8 calls=40: 1

## Calls at the output limit

A call reached its limit if its output tokens (reasoning included) were >= the limit: reasoning_max_tokens inside the reasoning and generate_answer nodes, 2000 elsewhere. Items without a trace are not included.

| run | items with trace | LLM calls | calls at limit | of which reasoning/answer | items with a call at limit | of which execution failures | max output tokens of a call |
|---|---|---|---|---|---|---|---|
| v2-h1d0 qwen3.8:27b crlt seed42 | 150 | 1119 | 0 | 0 | 0 | 0 | 1846 |
| v2-h1d0 qwen3.8:27b gtsqa seed42 | 148 | 1850 | 30 | 9 | 16 | 0 | 3000 |
| v2-h1d0 qwen3.8:27b gtsqa_ua seed42 | 100 | 1410 | 28 | 7 | 15 | 0 | 3000 |
| v1 qwen3.8:27b crlt seed42 | 150 | 737 | 6 | 2 | 6 | 2 | 3000 |
| v1.1 qwen3.8:27b crlt seed42 | 150 | 811 | 3 | 0 | 3 | 0 | 2283 |
| v1.1 qwen3.8:27b gtsqa seed42 | 148 | 1591 | 11 | 1 | 10 | 1 | 3000 |
| v1.1 qwen3.8:27b gtsqa_ua seed42 | 99 | 934 | 8 | 4 | 7 | 3 | 3000 |
| v2-h0d0 qwen3.8:27b crlt seed42 | 150 | 886 | 0 | 0 | 0 | 0 | 1773 |
| v2-h0d0 qwen3.8:27b gtsqa seed42 | 147 | 2043 | 17 | 4 | 15 | 0 | 3000 |
| v2-h0d0 qwen3.8:27b gtsqa_ua seed42 | 99 | 1422 | 33 | 12 | 14 | 0 | 3000 |
| v2-h1d0 qwen3.8:27b gtsqa seed43 | 146 | 1848 | 21 | 7 | 15 | 0 | 3000 |
| v2-h1d0 qwen3.8:27b gtsqa_ua seed43 | 99 | 1412 | 31 | 9 | 14 | 0 | 3000 |
| v1.1 qwen3.8:27b gtsqa seed43 | 147 | 1614 | 12 | 1 | 11 | 2 | 3000 |
| v1.1 qwen3.8:27b gtsqa_ua seed43 | 100 | 959 | 14 | 8 | 8 | 3 | 3000 |
| v1.1 qwen3.5:9b crlt seed42 | 150 | 1180 | 121 | 32 | 90 | 81 | 3000 |
| v1.1 qwen3.5:9b gtsqa seed42 | 146 | 1269 | 161 | 10 | 111 | 104 | 3000 |
| v1.1 qwen3.5:9b gtsqa_ua seed42 | 97 | 825 | 97 | 7 | 76 | 69 | 3000 |
| v2-h1d0 qwen3.5:9b crlt seed42 | 150 | 2072 | 292 | 61 | 117 | 0 | 3000 |
| v2-h1d0 qwen3.5:9b gtsqa seed42 | 148 | 2947 | 277 | 89 | 108 | 1 | 3000 |
| v2-h1d0 qwen3.5:9b gtsqa_ua seed42 | 100 | 2302 | 290 | 57 | 81 | 0 | 3000 |

## Run time: experiment item (end - start) versus span of the trace's observations

2624 items compared; difference min -0.27 s, max 0.00 s, mean -0.00 s.
