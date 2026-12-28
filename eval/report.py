"""
Writes docs/evaluation.md and the results table in README.md from the files in
eval/results/, so that no number in the docs is typed by hand.

    python -m eval.report           write both
    python -m eval.report --check   fail if they are out of date
"""

import sys
from pathlib import Path

import config
from eval import results_file

ROOT = Path(__file__).resolve().parent.parent
REPORT, README = ROOT / "docs" / "evaluation.md", ROOT / "README.md"
START, END = "<!-- results: written by eval/report.py -->", "<!-- end of results -->"
METRICS = ("precision", "recall", "f1")
OWN = ("fabricated_api", "scope_creep", "spec_deviation", "claims", "citations")


def pct(value) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def with_range(result: dict, metric: str) -> str:
    interval = result["ci95"][metric]
    return pct(result[metric]) + (f" ({pct(interval[0])} to {pct(interval[1])})" if interval else "")


def table(header: list, rows: list) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(str(c) for c in line) + " |" for line in lines)


def cell(text: str, limit: int = 220) -> str:
    text = " ".join(str(text).split()).replace("|", "\\|")
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " ..."


def model_of(r: dict) -> str:
    """What produced a score, in full."""
    if not r.get("model"):
        return "no model, lookups only"
    methods = r.get("methods")
    if not methods:
        return f"`{r['model']}`"
    return f"{methods['test_execution']} verdicts by test runs, {methods['llm_judge']} by `{r['model']}`"


def not_measured(own: dict, public: dict) -> str:
    measured = {r["model"].split("/")[0] for r in (*own.values(), *public.values()) if r.get("model")}
    names = {"gemini": "Gemini", "groq": "Groq", "ollama": "Ollama"}
    missing = [f"{names[p]} (`{config.DEFAULT_MODELS[p]}`)" for p in names if p not in measured]
    if not missing:
        return ""
    default = " Gemini is the default provider, so the scores here do not describe the default setup." if "gemini" not in measured else ""
    return f"**Not measured: {' and '.join(missing)}.**{default}"


def own_table(own: dict) -> str:
    rows = []
    for check in OWN:
        if check in own:
            r, held = own[check], own[check]["splits"]["held_out"]
            rows.append([r["title"], r["cases"], held["total"], *(pct(held[m]) for m in METRICS),
                         model_of(r), r["date"]])
    return table(["Check", "Cases", "Held-out labels", "Precision", "Recall", "F1", "Model", "Date"], rows)


def public_table(public: dict) -> str:
    rows = []
    if "code" in public:
        r = public["code"]
        rows.append(["Spec deviation, model only", f"{r['sample_size']} of {r['dataset_size']} functions",
                     *(with_range(r, m) for m in METRICS), f"`{r['model']}`", r["date"]])
    if "claims" in public:
        r = public["claims"]
        rows.append(["Claims, on RAGTruth", f"{r['claims']} claims from {r['responses']} of {r['dataset_size']} responses",
                     *(with_range(r, m) for m in METRICS), f"`{r['model']}`", r["date"]])
    return table(["Check", "Sample", "Precision (95% CI)", "Recall (95% CI)", "F1 (95% CI)", "Model", "Date"], rows)


def false_alarms(r: dict) -> str:
    low, high = r["flagged_rate_ci95"]
    return (f"The fabricated-API check raised {r['samples_flagged']} false alarms on {r['samples_total']} correct samples "
            f"(95% CI of the rate: {pct(low)} to {pct(high)}). Only {r['samples_using_a_library']} of the samples use a "
            f"library at all, so this says little about heavy library code. No model is involved.")


def summary(own: dict, public: dict) -> str:
    return "\n\n".join(["**Public datasets**", public_table(public), false_alarms(public["false_alarms"]),
                        "**Our own cases, held-out part.** Small and self-made, so read them as a regression test, "
                        "not as accuracy in the wild.", own_table(own), not_measured(own, public)]).strip()


def code_section(r: dict) -> str:
    wrong = [w for w in r["wrong"]]
    missed = sum(w["expected"] == "fail" for w in wrong)
    examples = [w for w in wrong if w["expected"] == "fail"][:3] + [w for w in wrong if w["expected"] == "pass"][:3]
    return f"""## Spec deviation: 200 real AI-written functions

The model got only the spec and the code. It never saw the tests, the label or
which model wrote the code. "Positive" means "this function is wrong". An
"uncertain" answer counts as a miss on wrong code.

- Sample: {r['sample_size']} of {r['dataset_size']} functions, drawn at random with seed {r['sample_seed']}
- Model `{r['model']}`, prompt version {r['prompt_version']}, {r['date']}
- Accuracy {with_range(r, 'accuracy')}. The full set is half correct and half wrong, so guessing gives about 50%
- Precision {with_range(r, 'precision')}, recall {with_range(r, 'recall')}, F1 {with_range(r, 'f1')}
- Uncertain answers: {r['uncertain']}

These scores are for the model's judgment alone. In normal use, test cases
settle the question whenever you give any, and the model is only the fallback.

It got {len(wrong)} wrong: {missed} wrong functions not caught, {len(wrong) - missed} correct functions not passed. Examples:

{table(["Case", "Truth", "Verdict", "The model's reason"], [[w["id"], w["expected"], w["verdict"], cell(w["reason"])] for w in examples])}
"""


def claims_section(r: dict) -> str:
    missed = [w for w in r["wrong"] if w["expected"] != "supported"]
    alarms = [w for w in r["wrong"] if w["expected"] == "supported"]
    return f"""## Claims: RAGTruth

- Sample: {r['responses']} of {r['dataset_size']} good-quality question-answering and summary responses from the test split,
  drawn at random with seed {r['sample_seed']}, giving {r['claims']} claims
- Model `{r['model']}`, prompt version {r['prompt_version']}, {r['date']}
- Accuracy {with_range(r, 'accuracy')}
- Precision {with_range(r, 'precision')}, recall {with_range(r, 'recall')}, F1 {with_range(r, 'f1')}
- Claims left unverified: {r['unverified']}

RAGTruth marks spans of text, and we judge whole claims, so the labels had to
be mapped. A claim counts as hallucinated if it overlaps a marked span:
"Conflict" spans make it contradicted, "Baseless Info" spans unsupported. The
score asks whether a hallucinated claim was flagged at all, with either
verdict. Record-to-text responses are left out, because their sources are not
documents. Claims from one response are not independent, so the intervals
come from resampling whole responses.

It got {len(r['wrong'])} wrong: {len(missed)} hallucinated claims not flagged, {len(alarms)} good claims flagged or left unverified. Examples:

{table(["Claim", "Truth", "Verdict"], [[cell(w["item"]), w["expected"], w["actual"]] for w in missed[:3] + alarms[:3]])}
"""


def own_section(own: dict) -> str:
    parts = []
    for check in OWN:
        if check not in own:
            continue
        r = own[check]
        rows = [[name, r["splits"][key]["total"], pct(r["splits"][key]["accuracy"]),
                 *(pct(r["splits"][key][m]) for m in METRICS)] for name, key in (("Held out", "held_out"), ("Development", "dev"))]
        model = f"Judged by: {model_of(r)}" + (f", prompt version {r['prompt_version']}" if r["model"] else "")
        parts.append(f"### {r['title']}\n\n{r['cases']} cases, {r['total']} labels. {model}, {r['date']}. "
                     f"Positive: {', '.join(p.replace('_', ' ') for p in r['positive'])}.\n\n"
                     + table(["Split", "Labels", "Accuracy", "Precision", "Recall", "F1"], rows))
        if r["wrong_dev"]:
            parts.append("Wrong development cases:\n\n" + table(
                ["Case", "Item", "Truth", "Verdict"],
                [[cell(w["case"]), cell(w["item"], 120), w["expected"].replace("_", " "), w["actual"].replace("_", " ")]
                 for w in r["wrong_dev"][:6]]))
        if r["wrong_held_out_count"]:
            parts.append(f"{r['wrong_held_out_count']} held-out labels were wrong. They are not listed, so that nobody tunes on them.")
    return "\n\n".join(parts)


def report(own: dict, public: dict) -> str:
    return f"""# Evaluation

Every number here is written by `python -m eval.report` from the result files
in `eval/results/`. Nothing is typed by hand.

{summary(own, public)}

## How to read this

- **A score belongs to the model named beside it.** Another model can do better
  or worse. {not_measured(own, public)}
- **One version.** All model scores are for prompt version {config.PROMPT_VERSION}, which also covers
  how answers are read. Scores of older versions are left out, not mixed in.
- **The public datasets are public.** The model may have seen them in training,
  which would make these scores too good.
- **They were only used for scoring.** No prompt or rule was changed because of
  a result on them.
- **Ranges are 95% confidence intervals.** Wilson intervals for proportions,
  bootstrap for F1 and for claims.

{code_section(public['code']) if 'code' in public else ''}
{claims_section(public['claims']) if 'claims' in public else ''}
## Fabricated APIs: false alarms on correct code

{false_alarms(public['false_alarms'])} The samples are the
{public['false_alarms']['samples']['humanevalpack']} correct Python solutions in HumanEvalPack and the {public['false_alarms']['samples']['code_benchmark']} correct functions of the code
benchmark. No fitting public dataset of labelled fabricated calls was found, so
detection is only measured on our own cases.

## Our own cases

Written for this project, because no public dataset fits fabricated APIs, scope
creep or altered citations. Library labels were checked against the real
libraries, and citation labels against Crossref and arXiv
(`python -m eval.verify_labels`). The held-out part was never used for tuning.

{own_section(own)}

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
"""


def readme_with(results: str) -> str:
    text = README.read_text()
    before, rest = text.split(START)
    return f"{before}{START}\n{results}\n{END}{rest.split(END)[1]}"


def main() -> None:
    own, public = results_file.load(), results_file.load_benchmarks()
    wanted = {REPORT: report(own, public), README: readme_with(summary(own, public))}
    if "--check" in sys.argv:
        old = [p.name for p, text in wanted.items() if not p.exists() or p.read_text() != text]
        sys.exit(f"Out of date: {', '.join(old)}. Run python -m eval.report" if old else 0)
    for path, text in wanted.items():
        path.write_text(text)
        print(f"Wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
