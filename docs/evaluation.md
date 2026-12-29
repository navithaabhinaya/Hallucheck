# Evaluation

Every number here is written by `python -m eval.report` from the result files
in `eval/results/`. Nothing is typed by hand.

**Public datasets**

| Check | Sample | Precision (95% CI) | Recall (95% CI) | F1 (95% CI) | Model | Date |
| --- | --- | --- | --- | --- | --- | --- |
| Spec deviation, model only | 200 of 200 functions | 65.8% (56.8% to 73.8%) | 77.0% (67.8% to 84.2%) | 71.0% (63.7% to 77.5%) | `ollama/qwen3:4b (4.0B, Q4_K_M, digest 359d7dd4bcda)` | 2026-12-29 |
| Claims, on RAGTruth | 155 claims from 30 of 1775 responses | 15.8% (0.0% to 33.3%) | 75.0% (0.0% to 100.0%) | 26.1% (0.0% to 48.0%) | `ollama/qwen3:4b (4.0B, Q4_K_M, digest 359d7dd4bcda)` | 2026-12-29 |

The fabricated-API check raised 0 false alarms on 264 correct samples (95% CI of the rate: 0.0% to 1.4%). Only 44 of the samples use a library at all, so this says little about heavy library code. No model is involved.

**Our own cases, held-out part.** Small and self-made, so read them as a regression test, not as accuracy in the wild.

| Check | Cases | Held-out labels | Precision | Recall | F1 | Model | Date |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Fabricated API check | 35 | 28 | 100.0% | 100.0% | 100.0% | no model, lookups only | 2026-12-28 |
| Scope creep check | 31 | 24 | 100.0% | 100.0% | 100.0% | `ollama/qwen3:4b (4.0B, Q4_K_M, digest 359d7dd4bcda)` | 2026-12-29 |
| Spec deviation check | 31 | 10 | 83.3% | 100.0% | 90.9% | 20 verdicts by test runs, 10 by `ollama/qwen3:4b (4.0B, Q4_K_M, digest 359d7dd4bcda)`, 1 by the parser (syntax error) | 2026-12-29 |
| Claims check | 8 | 14 | 100.0% | 100.0% | 100.0% | `ollama/qwen3:4b (4.0B, Q4_K_M, digest 359d7dd4bcda)` | 2026-12-29 |
| Citations check | 24 | 12 | 100.0% | 100.0% | 100.0% | no model, lookups only | 2026-12-28 |

**Checks that ask a model, in detail**

| Check and data | Unverified | Accuracy | Precision | Recall | F1 | Most common answer | F1 of flagging everything |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Spec deviation, code benchmark | 26 of 200 (13.0%) | 60.0% | 65.8% (56.8% to 73.8%) | 77.0% (67.8% to 84.2%) | 71.0% (63.7% to 77.5%) | always "fail": accuracy 50.0%, F1 66.7% | 66.7% |
| Claims, RAGTruth | 12 of 155 (7.7%) | 80.6% | 15.8% (0.0% to 33.3%) | 75.0% (0.0% to 100.0%) | 26.1% (0.0% to 48.0%) | always "supported": accuracy 97.4%, F1 0.0% | 5.0% |
| Spec deviation, own cases, only those the model judged (both splits) | 0 of 10 (0.0%) | 90.0% | 83.3% | 100.0% | 90.9% | always "fail": accuracy 50.0%, F1 66.7% | 66.7% |
| Claims, own cases, held out | 0 of 14 (0.0%) | 100.0% | 100.0% | 100.0% | 100.0% | always "contradicted": accuracy 35.7%, F1 78.3% | 78.3% |
| Scope creep, own cases, held out | 0 of 24 (0.0%) | 100.0% | 100.0% | 100.0% | 100.0% | always "in scope": accuracy 70.8%, F1 0.0% | 45.2% |

**How unverified cases are counted.** "Unverified" (or "uncertain") never counts
as flagged, and no case is left out of a score:

- On a real problem it is a miss, so it lowers recall and F1.
- On something fine it is not a false alarm, so precision does not change.
- Either way it counts as wrong in accuracy.

**What to compare with.** "Most common answer" is what you would score by always
giving the label that occurs most, without looking. If that label is "fine",
nothing is ever flagged and its F1 is 0%, which is easy to beat. So the last
column also gives the F1 of flagging everything.

**Not measured: Gemini (`gemini-3.6-flash`) and Groq (`openai/gpt-oss-20b`).** Gemini is the default provider, so the scores here do not describe the default setup.

## How to read this

- **A score belongs to the model named beside it.** Another model can do better
  or worse. **Not measured: Gemini (`gemini-3.6-flash`) and Groq (`openai/gpt-oss-20b`).** Gemini is the default provider, so the scores here do not describe the default setup.
- **One version per check.** A version covers the prompt, how answers are read and how long they
  may be. Spec deviation is at v4, claims and scope creep at v3. Scores of older
  versions are left out. The one exception is the comparison with the earlier code benchmark run below.
- **The public datasets are public.** The model may have seen them in training,
  which would make these scores too good.
- **They were only used for scoring, with one exception.** No prompt or rule was changed because of
  a result on them. One technical limit was: the code benchmark exposed answers that
  were cut off, see "What changed during the benchmark".
- **Ranges are 95% confidence intervals.** Wilson intervals for proportions,
  bootstrap for F1 and for claims.

## Spec deviation: 200 real AI-written functions

The model got only the spec and the code. It never saw the tests, the label or
which model wrote the code. "Positive" means "this function is wrong".

- Sample: 200 of 200 functions, drawn at random with seed 42
- Model `ollama/qwen3:4b (4.0B, Q4_K_M, digest 359d7dd4bcda)`, prompt version v4, 2026-12-29
- Unverified: 26 of 200 (13.0%), of which 9 were wrong functions and count as misses.
  22 of them were cut off at the limit of 1000 tokens
- Precision 65.8% (56.8% to 73.8%), recall 77.0% (67.8% to 84.2%), F1 71.0% (63.7% to 77.5%)
- Accuracy 60.0% (53.1% to 66.5%)
- Most common answer, always "fail": accuracy 50.0%, F1 66.7%. The full set is half correct and half wrong
- **The F1 range includes 66.7%, the score of flagging everything, so on F1 this check is not shown to be better than that.**

These scores are for the model's judgment alone. In normal use, test cases
settle the question whenever you give any, and the model is only the fallback.

It got 80 wrong: 14 wrong functions passed, 40 correct functions flagged,
26 left undecided. Examples, in the order they were drawn:

| Case | Spec | Truth | Verdict | The model's reason |
| --- | --- | --- | --- | --- |
| bench-063 | Write a Python function named `same_chars`. Check if two words have the same characters. >>> same_chars('eabcdzzzz', 'dddzzzzzzzddeddabc') True >>> same_chars('abcd', 'dddddddabc') True >>> same_chars('dddddddabc', ... | fail | pass | The function checks if the sorted versions of both strings are equal. Since sorting removes order and only keeps character counts, this correctly determines if both strings have the same characters with the same ... |
| bench-189 | Write a Python function named `rotate_right`. Write a function to rotate a given list by specified number of items to the right direction. | fail | pass | The function takes a list `l` and an integer `m`, then returns the list from index `m` to the end concatenated with the list from the start to index `m`. This correctly rotates the list to the right by `m` positions. |
| bench-007 | Write a Python function named `long_words`. Write a function to shortlist words that are longer than n from a given list of words. | pass | fail | The function uses `s.split()` which splits the input string `s` into a list of words, but the spec says to shortlist words from a given list of words. The function expects a string `s` as input, but the spec implies the ... |
| bench-058 | Write a Python function named `hexagonal_num`. Write a function to find the nth hexagonal number. | pass | fail | The formula for the nth hexagonal number is n*(2*n - 1), but the standard formula is n*(2*n - 1) which is correct. Wait, let me double-check. The nth hexagonal number is given by H_n = n*(2*n - 1). For example, H_1 = 1, ... |
| bench-036 | Write a Python function named `iscube`. Write a function that takes an integer a and returns True if this ingeger is a cube of some integer number. Note: you may assume the input is always valid. Examples: iscube(1) ==> ... | pass | uncertain | Not judged: The model did not return valid JSON: '{\n "function_name": "iscube",\n "verdict": "fail",\n "reason": "The function uses rounding which can cause incorrect results for non-integer cube roots. For example, 8 ... |

### What changed during the benchmark

The benchmark itself exposed a fault. Answers of the local model were limited to
300 tokens, and 19 of the first 100 were cut off in the middle of the explanation.
A cut-off answer cannot be read, so it ended as "unverified". No wrong verdict was
shown, but the score was flattered: in 14 of the 19, the model had already written "fail"
about correct code.

The limit was raised once, to 1000 tokens, a value fixed before the new run and not
adjusted after it. The prompt, the model and the reading of answers stayed the
same. All 200 functions and our own spec-deviation cases were then run again. The
other checks never used this limit, so their results stand.

The same first 100 functions, before and after:

| Run | Token limit | Cut off | Unverified | Precision | Recall | F1 | Accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Before (v3) | 300 | 19 | 21 of 100 (21.0%) | 67.3% (53.8% to 78.5%) | 76.1% (62.1% to 86.1%) | 71.4% (60.7% to 81.0%) | 57.0% (47.2% to 66.3%) |
| After (v4) | 1000 | 10 | 12 of 100 (12.0%) | 62.3% (49.7% to 73.4%) | 82.6% (69.3% to 90.9%) | 71.0% (60.7% to 80.0%) | 60.0% (50.2% to 69.1%) |

Because the benchmark prompted this change, its new score is not fully independent of it.

## Claims: RAGTruth

- Sample: 30 of 1775 good-quality question-answering and summary responses from the test split,
  drawn at random with seed 42, giving 155 claims
- Model `ollama/qwen3:4b (4.0B, Q4_K_M, digest 359d7dd4bcda)`, prompt version v3, 2026-12-29
- Unverified: 12 of 155 (7.7%), of which 0 were hallucinated claims and count as misses
- Precision 15.8% (0.0% to 33.3%), recall 75.0% (0.0% to 100.0%), F1 26.1% (0.0% to 48.0%)
- Accuracy 80.6% (73.3% to 86.5%). Here the exact verdict has to match
- **Only 4 of the 155 claims are hallucinated** by RAGTruth's labels, so recall and F1 rest on
  very few cases. Precision says more: 16 of 19 flags were on claims labelled as fine
- Most common answer, always "supported": accuracy 97.4%, F1 0.0%
- **The F1 range includes 5.0%, the score of flagging everything, so on F1 this check is not shown to be better than that.**

RAGTruth marks spans of text, and we judge whole claims, so the labels had to
be mapped. A claim counts as hallucinated if it overlaps a marked span:
"Conflict" spans make it contradicted, "Baseless Info" spans unsupported. The
score asks whether a hallucinated claim was flagged at all, with either
verdict. Record-to-text responses are left out, because their sources are not
documents. Claims from one response are not independent, so the intervals
come from resampling whole responses.

It got 17 wrong on that question: 1 hallucinated claims called supported, 0 hallucinated
claims left unverified, 16 good claims flagged. Examples, in the order they were drawn:

| Claim | Truth | Verdict |
| --- | --- | --- |
| APhA opposes the use of drugs for lethal injection due to the risk of botched executions, citing instances where inmates have writhed in pain for extended periods. | unsupported | supported |
| Place the ribs in the baking pan and bake at 350°F for 2-3 hours, or until the ribs are tender and the meat starts to pull away from the bone. | supported | unsupported |
| Passage 2 states that Gemini is a mutable sign in the zodiac that precedes the summer season and announces change. | supported | contradicted |
| Therefore, the history of the word Gemini can be traced back to ancient Greek mythology, specifically the story of Castor and Pollux, who were considered to be twins and were associated with the constellation Gemini. | supported | unsupported |
| The company aims to land the rocket's bottom stage upright on a platform in the Atlantic Ocean, which has never been done before. | supported | contradicted |

## Fabricated APIs: false alarms on correct code

The fabricated-API check raised 0 false alarms on 264 correct samples (95% CI of the rate: 0.0% to 1.4%). Only 44 of the samples use a library at all, so this says little about heavy library code. No model is involved. The samples are the
164 correct Python solutions in HumanEvalPack and the 100 correct functions of the code
benchmark. No fitting public dataset of labelled fabricated calls was found, so
detection is only measured on our own cases.

## Our own cases

Written for this project, because no public dataset fits fabricated APIs, scope
creep or altered citations. Library labels were checked against the real
libraries, and citation labels against Crossref and arXiv
(`python -m eval.verify_labels`). The held-out part was never used for tuning.

### Fabricated API check

35 cases, 76 labels. Judged by: no model, lookups only, 2026-12-28. Positive: fabricated.

| Split | Labels | Accuracy | Precision | Recall | F1 |
| --- | --- | --- | --- | --- | --- |
| Held out | 28 | 100.0% | 100.0% | 100.0% | 100.0% |
| Development | 48 | 100.0% | 100.0% | 100.0% | 100.0% |

No development label was wrong, so there is no example to show from this set.

### Scope creep check

31 cases, 64 labels. Judged by: `ollama/qwen3:4b (4.0B, Q4_K_M, digest 359d7dd4bcda)`, prompt version v3, 2026-12-29. Positive: scope creep.

| Split | Labels | Accuracy | Precision | Recall | F1 | Unverified | Most common answer |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Held out | 24 | 100.0% | 100.0% | 100.0% | 100.0% | 0 of 24 (0.0%) | always "in scope": accuracy 70.8%, F1 0.0% |
| Development | 40 | 100.0% | 100.0% | 100.0% | 100.0% | 0 of 40 (0.0%) | always "in scope": accuracy 77.5%, F1 0.0% |

No development label was wrong, so there is no example to show from this set.

### Spec deviation check

31 cases, 31 labels. Judged by: 20 verdicts by test runs, 10 by `ollama/qwen3:4b (4.0B, Q4_K_M, digest 359d7dd4bcda)`, 1 by the parser (syntax error), prompt version v4, 2026-12-29. Positive: fail.

| Split | Labels | Accuracy | Precision | Recall | F1 | Unverified | Most common answer |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Held out | 10 | 90.0% | 83.3% | 100.0% | 90.9% | 0 of 10 (0.0%) | always "fail": accuracy 50.0%, F1 66.7% |
| Development | 21 | 100.0% | 100.0% | 100.0% | 100.0% | 0 of 21 (0.0%) | always "fail": accuracy 47.6%, F1 64.5% |
| Both, only those the model judged | 10 | 90.0% | 83.3% | 100.0% | 90.9% | 0 of 10 (0.0%) | always "fail": accuracy 50.0%, F1 66.7% |

No development label was wrong, so there is no example to show from this set. The benchmark above has real ones.

Wrong held-out labels: 1. They are counted but not listed, so that nobody tunes on them.

### Claims check

8 cases, 28 labels. Judged by: `ollama/qwen3:4b (4.0B, Q4_K_M, digest 359d7dd4bcda)`, prompt version v3, 2026-12-29. Positive: contradicted, unsupported.

| Split | Labels | Accuracy | Precision | Recall | F1 | Unverified | Most common answer |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Held out | 14 | 100.0% | 100.0% | 100.0% | 100.0% | 0 of 14 (0.0%) | always "contradicted": accuracy 35.7%, F1 78.3% |
| Development | 14 | 100.0% | 100.0% | 100.0% | 100.0% | 0 of 14 (0.0%) | always "supported": accuracy 42.9%, F1 0.0% |

No development label was wrong, so there is no example to show from this set. The benchmark above has real ones.

### Citations check

24 cases, 24 labels. Judged by: no model, lookups only, 2026-12-28. Positive: mismatch, not found.

| Split | Labels | Accuracy | Precision | Recall | F1 |
| --- | --- | --- | --- | --- | --- |
| Held out | 12 | 100.0% | 100.0% | 100.0% | 100.0% |
| Development | 12 | 100.0% | 100.0% | 100.0% | 100.0% |

No development label was wrong, so there is no example to show from this set.

## Reproduce it

```bash
pip install -r requirements-dev.txt -c requirements.lock
python -m eval.download_benchmarks      # pinned versions, checked by hash
python -m eval.scorer --save            # also scorer_scope_creep, scorer_spec_deviation,
                                        # scorer_claims, scorer_citations
python -m eval.benchmark_false_alarms
python -m eval.benchmark_code           # stops at a quota limit; run again to continue
python -m eval.benchmark_claims --responses 30
python -m eval.report
```

The code benchmark file is not in the repo and cannot be downloaded by the
script. It is a subset of the source below.

## Sources

**Code benchmark.** Andriushchenko et al., "Efficient Hallucination Detection
in Automatic Code Generation", Findings of ACL 2026,
https://aclanthology.org/2026.findings-acl.2143/. Data:
https://github.com/datapaf/CodeHallucinationDetection (MIT, commit 4681508).
Code samples from Collu-Bench (BSD-3-Clause-Clear),
https://huggingface.co/datasets/lt-asset/collu-bench. Our subset: 200 Python
samples, 100 correct, 100 wrong, one per task, seed 42, only rows whose label
agreed with their tests. Our scores cannot be compared with the paper's: they
detect lines, we judge whole functions. The tasks originally come from
[MBPP](https://github.com/google-research/google-research/tree/master/mbpp)
(138; CC BY 4.0; Austin et al., "Program Synthesis with Large Language Models",
2021, https://arxiv.org/abs/2108.07732) and
[HumanEval](https://github.com/openai/human-eval) (62; MIT; Chen et al.,
"Evaluating Large Language Models Trained on Code", 2021,
https://arxiv.org/abs/2107.03374).

**HumanEvalPack** (MIT). Muennighoff et al., "OctoPack: Instruction Tuning Code
Large Language Models", 2023, https://arxiv.org/abs/2308.07124. Data:
https://huggingface.co/datasets/bigcode/humanevalpack, commit 9a41762.

**RAGTruth** (MIT). Niu et al., "RAGTruth: A Hallucination Corpus for
Developing Trustworthy Retrieval-Augmented Language Models", ACL 2024,
https://arxiv.org/abs/2401.00396. Data:
https://github.com/ParticleMedia/RAGTruth, commit c103204.
