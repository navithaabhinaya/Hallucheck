# Evaluation

Every number here is written by `python -m eval.report` from the result files
in `eval/results/`. Nothing is typed by hand.

**Public datasets**

| Check | Sample | Precision (95% CI) | Recall (95% CI) | F1 (95% CI) | Model | Date |
| --- | --- | --- | --- | --- | --- | --- |

The fabricated-API check raised 0 false alarms on 264 correct samples (95% CI of the rate: 0.0% to 1.4%). Only 44 of the samples use a library at all, so this says little about heavy library code. No model is involved.

**Our own cases, held-out part.** Small and self-made, so read them as a regression test, not as accuracy in the wild.

| Check | Cases | Held-out labels | Precision | Recall | F1 | Model | Date |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Fabricated API check | 35 | 28 | 100.0% | 100.0% | 100.0% | no model, lookups only | 2026-12-28 |
| Citations check | 24 | 12 | 100.0% | 100.0% | 100.0% | no model, lookups only | 2026-12-28 |

**Not measured: Gemini (`gemini-3.6-flash`) and Groq (`openai/gpt-oss-20b`) and Ollama (`qwen3:4b`).** Gemini is the default provider, so the scores here do not describe the default setup.

## How to read this

- **A score belongs to the model named beside it.** Another model can do better
  or worse. **Not measured: Gemini (`gemini-3.6-flash`) and Groq (`openai/gpt-oss-20b`) and Ollama (`qwen3:4b`).** Gemini is the default provider, so the scores here do not describe the default setup.
- **One version.** All model scores are for prompt version v3, which also covers
  how answers are read. Scores of older versions are left out, not mixed in.
- **The public datasets are public.** The model may have seen them in training,
  which would make these scores too good.
- **They were only used for scoring.** No prompt or rule was changed because of
  a result on them.
- **Ranges are 95% confidence intervals.** Wilson intervals for proportions,
  bootstrap for F1 and for claims.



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

### Citations check

24 cases, 24 labels. Judged by: no model, lookups only, 2026-12-28. Positive: mismatch, not found.

| Split | Labels | Accuracy | Precision | Recall | F1 |
| --- | --- | --- | --- | --- | --- |
| Held out | 12 | 100.0% | 100.0% | 100.0% | 100.0% |
| Development | 12 | 100.0% | 100.0% | 100.0% | 100.0% |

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
detect lines, we judge whole functions.

**HumanEvalPack** (MIT). Muennighoff et al., "OctoPack: Instruction Tuning Code
Large Language Models", 2023, https://arxiv.org/abs/2308.07124. Data:
https://huggingface.co/datasets/bigcode/humanevalpack, commit 9a41762.

**RAGTruth** (MIT). Niu et al., "RAGTruth: A Hallucination Corpus for
Developing Trustworthy Retrieval-Augmented Language Models", ACL 2024,
https://arxiv.org/abs/2401.00396. Data:
https://github.com/ParticleMedia/RAGTruth, commit c103204.
