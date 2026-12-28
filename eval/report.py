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
    return f"{methods['test_execution']} verdicts by test runs, {methods['llm_judge']} by `{r['model']}`, {methods['parser']} by the parser (syntax error)"


def not_measured(own: dict, public: dict) -> str:
    measured = {r["model"].split("/")[0] for r in (*own.values(), *public.values()) if r.get("model")}
    names = {"gemini": "Gemini", "groq": "Groq", "ollama": "Ollama"}
    missing = [f"{names[p]} (`{config.DEFAULT_MODELS[p]}`)" for p in names if p not in measured]
    if not missing:
        return ""
    default = " Gemini is the default provider, so the scores here do not describe the default setup." if "gemini" not in measured else ""
    return f"**Not measured: {' and '.join(missing)}.**{default}"


def unverified(r: dict) -> str:
    return f"{r['unverified']['count']} of {r['total']} ({pct(r['unverified']['rate'])})"


def baseline(r: dict) -> str:
    """The most common answer, given every time."""
    b = r["most_common"]
    return f"always \"{b['answer'].replace('_', ' ')}\": accuracy {pct(b['accuracy'])}, F1 {pct(b['f1'])}"


def model_table(own: dict, public: dict) -> str:
    """Every check that asks a model, on every dataset it was measured on."""
    rows = []

    def add(name, r, ranges=False):
        rows.append([name, unverified(r), pct(r["accuracy"]),
                     *(with_range(r, m) if ranges else pct(r[m]) for m in METRICS), baseline(r), pct(r["flag_everything_f1"])])

    if "code" in public:
        add("Spec deviation, code benchmark", public["code"], True)
    if "claims" in public:
        add("Claims, RAGTruth", public["claims"], True)
    if "spec_deviation" in own:
        add("Spec deviation, own cases, only those the model judged (both splits)", own["spec_deviation"]["model_only"])
    for check, name in (("claims", "Claims"), ("scope_creep", "Scope creep")):
        if check in own:
            add(f"{name}, own cases, held out", own[check]["splits"]["held_out"])
    return table(["Check and data", "Unverified", "Accuracy", "Precision", "Recall", "F1",
                  "Most common answer", "F1 of flagging everything"], rows)


HOW_COUNTED = """**How unverified cases are counted.** "Unverified" (or "uncertain") never counts
as flagged, and no case is left out of a score:

- On a real problem it is a miss, so it lowers recall and F1.
- On something fine it is not a false alarm, so precision does not change.
- Either way it counts as wrong in accuracy.

**What to compare with.** "Most common answer" is what you would score by always
giving the label that occurs most, without looking. If that label is "fine",
nothing is ever flagged and its F1 is 0%, which is easy to beat. So the last
column also gives the F1 of flagging everything."""


def verdict_on(r: dict) -> str:
    """Says plainly whether a benchmark score beats answering without looking."""
    best = max(r["most_common"]["f1"] or 0, r["flag_everything_f1"] or 0)
    low, high = r["ci95"]["f1"]
    if low > best:
        return f"The F1 is better than the best answer without looking ({pct(best)}), also at the low end of its range."
    if high < best:
        return f"**The F1 is worse than flagging everything ({pct(best)}).**"
    return f"**The F1 range includes {pct(best)}, the score of flagging everything, so on F1 this check is not shown to be better than that.**"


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
                        "not as accuracy in the wild.", own_table(own),
                        "**Checks that ask a model, in detail**", model_table(own, public), HOW_COUNTED, not_measured(own, public)]).strip()


def examples(missed: list, alarms: list, undecided: list) -> list:
    """Up to 5, in the order they were drawn, not picked by hand: missed problems
    first, but at least one of every kind that occurred."""
    chosen = missed[:5 - min(len(alarms), 2) - min(len(undecided), 1)] + alarms[:2] + undecided[:1]
    rest = [w for w in missed + alarms + undecided if w not in chosen]
    return (chosen + rest)[:5]


def code_section(r: dict) -> str:
    wrong = r["wrong"]
    missed = [w for w in wrong if w["expected"] == "fail" and w["verdict"] == "pass"]
    alarms = [w for w in wrong if w["expected"] == "pass" and w["verdict"] == "fail"]
    undecided = [w for w in wrong if w["verdict"] == "uncertain"]
    return f"""## Spec deviation: 200 real AI-written functions

The model got only the spec and the code. It never saw the tests, the label or
which model wrote the code. "Positive" means "this function is wrong".

- Sample: {r['sample_size']} of {r['dataset_size']} functions, drawn at random with seed {r['sample_seed']}
- Model `{r['model']}`, prompt version {r['prompt_version']}, {r['date']}
- Unverified: {unverified(r)}, of which {r['unverified']['on_problems']} were wrong functions and count as misses.
  {r['cut_off']} of them were cut off at the limit of {r['max_answer_tokens']} tokens
- Precision {with_range(r, 'precision')}, recall {with_range(r, 'recall')}, F1 {with_range(r, 'f1')}
- Accuracy {with_range(r, 'accuracy')}
- Most common answer, {baseline(r)}. The full set is half correct and half wrong
- {verdict_on(r)}

These scores are for the model's judgment alone. In normal use, test cases
settle the question whenever you give any, and the model is only the fallback.

It got {len(wrong)} wrong: {len(missed)} wrong functions passed, {len(alarms)} correct functions flagged,
{len(undecided)} left undecided. Examples, in the order they were drawn:

{table(["Case", "Spec", "Truth", "Verdict", "The model's reason"], [[w["id"], cell(w["spec"]), w["expected"], w["verdict"], cell(w["reason"])] for w in examples(missed, alarms, undecided)])}
"""


def change_section(old: dict, new: dict) -> str:
    def line(name, r):
        return [name, r["max_answer_tokens"], r["cut_off"], unverified(r), *(with_range(r, m) for m in METRICS), with_range(r, "accuracy")]

    cut = old["cut_off_verdicts"]
    return f"""### What changed during the benchmark

The benchmark itself exposed a fault. Answers of the local model were limited to
{old['max_answer_tokens']} tokens, and {old['cut_off']} of the first {old['total']} were cut off in the middle of the explanation.
A cut-off answer cannot be read, so it ended as "unverified". No wrong verdict was
shown, but the score was flattered: in {cut['fail_on_correct_code']} of the {old['cut_off']}, the model had already written "fail"
about correct code.

The limit was raised once, to {new['max_answer_tokens']} tokens, a value fixed before the new run and not
adjusted after it. The prompt, the model and the reading of answers stayed the
same. All {new['dataset_size']} functions and our own spec-deviation cases were then run again. The
other checks never used this limit, so their results stand.

The same first {old['total']} functions, before and after:

{table(["Run", "Token limit", "Cut off", "Unverified", "Precision", "Recall", "F1", "Accuracy"], [line(f"Before ({old['prompt_version']})", old), line(f"After ({new['prompt_version']})", new["first_100"])])}

Because the benchmark prompted this change, its new score is not fully independent of it.
"""


def claims_section(r: dict) -> str:
    problems = [w for w in r["wrong"] if w["expected"] != "supported"]
    missed = [w for w in problems if w["actual"] == "supported"]
    undecided = [w for w in problems if w["actual"] == "unverified"]
    alarms = [w for w in r["wrong"] if w["expected"] == "supported"]
    return f"""## Claims: RAGTruth

- Sample: {r['responses']} of {r['dataset_size']} good-quality question-answering and summary responses from the test split,
  drawn at random with seed {r['sample_seed']}, giving {r['claims']} claims
- Model `{r['model']}`, prompt version {r['prompt_version']}, {r['date']}
- Unverified: {unverified(r)}, of which {r['unverified']['on_problems']} were hallucinated claims and count as misses
- Precision {with_range(r, 'precision')}, recall {with_range(r, 'recall')}, F1 {with_range(r, 'f1')}
- Accuracy {with_range(r, 'accuracy')}. Here the exact verdict has to match
- Most common answer, {baseline(r)}
- {verdict_on(r)}

RAGTruth marks spans of text, and we judge whole claims, so the labels had to
be mapped. A claim counts as hallucinated if it overlaps a marked span:
"Conflict" spans make it contradicted, "Baseless Info" spans unsupported. The
score asks whether a hallucinated claim was flagged at all, with either
verdict. Record-to-text responses are left out, because their sources are not
documents. Claims from one response are not independent, so the intervals
come from resampling whole responses.

It got {len(r['wrong'])} wrong on that question: {len(missed)} hallucinated claims called supported, {len(undecided)} hallucinated
claims left unverified, {len(alarms)} good claims flagged. Examples, in the order they were drawn:

{table(["Claim", "Truth", "Verdict"], [[cell(w["item"]), w["expected"], w["actual"]] for w in examples(missed, alarms, undecided)])}
"""


def own_section(own: dict) -> str:
    parts = []
    for check in OWN:
        if check not in own:
            continue
        r = own[check]
        splits = [("Held out", r["splits"]["held_out"]), ("Development", r["splits"]["dev"])]
        if r["model"] and r.get("methods"):
            splits.append(("Both, only those the model judged", r["model_only"]))
        header = ["Split", "Labels", "Accuracy", "Precision", "Recall", "F1"]
        rows = [[name, m["total"], pct(m["accuracy"]), *(pct(m[k]) for k in METRICS)] for name, m in splits]
        if r["model"]:
            header += ["Unverified", "Most common answer"]
            rows = [row + [unverified(m), baseline(m)] for row, (_, m) in zip(rows, splits)]
        model = f"Judged by: {model_of(r)}" + (f", prompt version {r['prompt_version']}" if r["model"] else "")
        parts.append(f"### {r['title']}\n\n{r['cases']} cases, {r['total']} labels. {model}, {r['date']}. "
                     f"Positive: {', '.join(p.replace('_', ' ') for p in r['positive'])}.\n\n" + table(header, rows))
        wrong, hidden = r["wrong_dev"], r["wrong_held_out_count"]
        if wrong:
            parts.append(f"Wrong development labels ({min(len(wrong), 5)} of {len(wrong)} shown):\n\n" + table(
                ["Case", "Item", "Truth", "Verdict"],
                [[cell(w["case"]), cell(w["item"], 120), w["expected"].replace("_", " "), w["actual"].replace("_", " ")]
                 for w in wrong[:5]]))
        else:
            parts.append("No development label was wrong, so there is no example to show from this set."
                         + (" The benchmark above has real ones." if check in ("claims", "spec_deviation") else ""))
        if hidden:
            parts.append(f"Wrong held-out labels: {hidden}. They are counted but not listed, so that nobody tunes on them.")
    return "\n\n".join(parts)


def report(own: dict, public: dict) -> str:
    return f"""# Evaluation

Every number here is written by `python -m eval.report` from the result files
in `eval/results/`. Nothing is typed by hand.

{summary(own, public)}

## How to read this

- **A score belongs to the model named beside it.** Another model can do better
  or worse. {not_measured(own, public)}
- **One version per check.** A version covers the prompt, how answers are read and how long they
  may be. Spec deviation is at {config.version_of("spec_deviation")}, claims and scope creep at {config.version_of("claims")}. Scores of older
  versions are left out. The one exception is the comparison with the earlier code benchmark run below.
- **The public datasets are public.** The model may have seen them in training,
  which would make these scores too good.
- **They were only used for scoring, with one exception.** No prompt or rule was changed because of
  a result on them. One technical limit was: the code benchmark exposed answers that
  were cut off, see "What changed during the benchmark".
- **Ranges are 95% confidence intervals.** Wilson intervals for proportions,
  bootstrap for F1 and for claims.

{code_section(public['code']) + chr(10) + change_section(results_file.load_superseded(), public['code']) if 'code' in public else ''}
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
