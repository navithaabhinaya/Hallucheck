# HalluCheck

Finds hallucinations in AI-written Python code and documents. It runs on your
own computer, with a web UI, a command line and a CI mode.

![Code check](docs/images/code.png)

| You give it | It checks |
|---|---|
| **Code** and the spec it was written for | Fabricated APIs: do the imports and library calls exist?<br>Scope: is there anything the spec did not ask for?<br>Spec deviation: does the code do what the spec says? |
| **Text** and, if you have one, its source (a file or pasted text) | Claims: does the source back each statement?<br>Citations: do the references exist, with these authors, title and year? |

Every finding shows how it was reached (a lookup, a test run or an AI
judgment) and the evidence for it. What could not be checked is "unverified",
never "fine" and never "fake".

**Copy fix prompt** puts the problems found, with their evidence, into a prompt
for the AI that wrote the code or text. It is a fixed template, so no model can
add anything to it. AI judgments are marked "please check", and unverified items
are only counted. Read it before you use it: it is only as right as the findings.

## Setup

You need Linux, macOS or WSL, with [Python](https://www.python.org/downloads/)
3.12 or newer and [Node.js](https://nodejs.org/) 22 or newer.
[Docker](https://docs.docker.com/get-docker/) or
[Podman](https://podman.io/docs/installation) is only needed to run test cases.

```bash
git clone https://github.com/navithaabhinaya/Hallucheck.git
cd Hallucheck
cp .env.example .env      # then choose a model, see below
./start.sh
```

Open http://127.0.0.1:5173. The first start installs packages and builds the
sandbox image. `start.sh` tells you what is missing and how to fix it.

### Choose a model

Fabricated-API checks, citation checks and test cases need no model and no key.
The other checks do. Set it in `.env`:

| `LLM_PROVIDER` | You need | Who receives your text |
|---|---|---|
| `gemini` (default) | `GEMINI_API_KEY`, [free](https://aistudio.google.com/apikey) | Google |
| `groq` | `GROQ_API_KEY`, [free](https://console.groq.com/keys) | Groq |
| `ollama` | [Ollama](https://ollama.com) and `ollama pull qwen3:4b` | Nobody, it runs on your computer |

"Your text" is the spec and code, or the claims and the matching passages of
the source. Whatever the provider, package names are looked up at PyPI,
references at Crossref, arXiv and doi.org, and cited web pages are opened.
Set `LLM_MODEL` to use another model than the provider's default.

## Command line

```bash
pip install .             # gives you the `hallucheck` command

hallucheck --spec spec.txt --code generated.py --test-cases tests.json
hallucheck --code generated.py --checks fabricated_api    # no spec or key needed
hallucheck claims --text answer.md --source report.pdf
hallucheck citations --text answer.md
hallucheck doctor         # what is set up, and how to fix what is not
hallucheck build-sandbox  # needed once, to run test cases
```

Add `--json` for machine-readable output. Try it on the sample files:

```bash
hallucheck --spec data/sample_docs/sample_spec.txt --code data/sample_docs/sample_code.py --test-cases data/sample_docs/sample_test_cases.json
```

| Exit code | Meaning |
|---|---|
| 0 | No problem found. Unverified results may remain; their number is printed |
| 1 | A problem was found |
| 2 | The tool could not do its job, and no problem was found |

To check every pull request of a project, copy
[examples/check-pull-request.yml](examples/check-pull-request.yml) into its
`.github/workflows/` folder. It needs no key.

## Results

<!-- results: written by eval/report.py -->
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
<!-- end of results -->

The method, the sources, the cases it gets wrong and how to repeat the
measurements are in [docs/evaluation.md](docs/evaluation.md).

## Known limits

- An AI judgment can be wrong, in both directions. Give test cases when you can.
- Library calls are checked against the versions installed next to HalluCheck.
  A call into a library that is not installed is unverified.
- A reference that no index knows is "unsupported". That is not proof it is fake.
- Scanned PDFs have no text to read, and are refused.

The full list is in [docs/known-limits.md](docs/known-limits.md).

## More

![Document check](docs/images/document.png)

- [Architecture](docs/architecture.md): how it works and why it is built this way
- [Add a checker](docs/adding-a-checker.md)
- [Changelog](CHANGELOG.md)

Run the tests:

```bash
pip install -r requirements-dev.txt -c requirements.lock
python -m pytest                        # no network and no key needed
python eval/regression_gate.py          # the gate CI runs on every push
cd frontend && npm ci && npm run e2e    # needs Chrome
```

## Licence

[MIT](LICENSE). Third-party parts are listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

The spec-deviation score uses data from Andriushchenko et al., "Efficient
Hallucination Detection in Automatic Code Generation", Findings of ACL 2026,
https://aclanthology.org/2026.findings-acl.2143/
([data](https://github.com/datapaf/CodeHallucinationDetection), MIT, 4681508),
with code samples from
[Collu-Bench](https://huggingface.co/datasets/lt-asset/collu-bench)
(BSD-3-Clause-Clear). Our subset: 200 Python samples, 100 correct, 100 wrong,
one per task, seed 42, only rows whose label agreed with their tests. The tasks
come from [MBPP](https://github.com/google-research/google-research/tree/master/mbpp)
(CC BY 4.0) and [HumanEval](https://github.com/openai/human-eval) (MIT). The
claims score uses [RAGTruth](https://github.com/ParticleMedia/RAGTruth) (MIT),
and the false-alarm test
[HumanEvalPack](https://huggingface.co/datasets/bigcode/humanevalpack) (MIT).
