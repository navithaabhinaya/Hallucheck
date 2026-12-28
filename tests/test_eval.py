"""Phase 1 dataset work: split sizes, metrics, and scorers (Gemini mocked)."""

import json
import re

import pytest

from eval import golden_set_fabricated_api, golden_set_scope_creep, golden_set_spec_deviation
from eval import scorer_scope_creep, scorer_spec_deviation
from eval.metrics import compute, for_mlflow, print_results, summarise

SETS = [golden_set_fabricated_api.GOLDEN_SET, golden_set_scope_creep.GOLDEN_SET,
        golden_set_spec_deviation.GOLDEN_SET]
CRITERIA = json.dumps({"criteria": []})


@pytest.mark.parametrize("golden_set", SETS)
def test_each_set_has_30_unique_cases_and_a_held_out_split(golden_set):
    assert len({c["id"] for c in golden_set}) == len(golden_set) >= 30
    assert sum(c["split"] == "held_out" for c in golden_set) >= 10
    assert all(c["split"] == "dev" for c in golden_set if c.get("core"))


def row(expected, actual, split="dev"):
    return {"case": "c", "item": "i", "split": split, "expected": expected, "actual": actual}


def test_precision_recall_f1():
    m = compute([row("bad", "bad"), row("bad", "ok"), row("ok", "bad"), row("ok", "bad"), row("ok", "ok")], "bad")
    assert (m["precision"], m["recall"], m["accuracy"]) == (1 / 3, 1 / 2, 2 / 5)
    assert m["f1"] == pytest.approx(0.4)


def test_undefined_metrics_are_none_and_not_logged():
    results = summarise([row("ok", "ok")], "bad", cases=1)
    assert results["precision"] is results["recall"] is results["f1"] is None
    assert for_mlflow(results) == {"accuracy": 1, "dev_accuracy": 1}


def test_held_out_misses_are_counted_but_not_named(capsys):
    rows = [row("bad", "ok"), {**row("bad", "ok", "held_out"), "case": "secret_case"}]
    print_results("T", summarise(rows, "bad", cases=2))
    out = capsys.readouterr().out
    assert "secret_case" not in out and "1 held-out label(s)" in out


def test_deviation_scorer_spends_no_llm_calls_on_cases_with_tests(llm, monkeypatch):
    with_tests = [c for c in scorer_spec_deviation.GOLDEN_SET if c["test_cases"]]
    monkeypatch.setattr(scorer_spec_deviation, "GOLDEN_SET", with_tests)
    results = scorer_spec_deviation.run_scorer()
    assert llm.calls == []
    assert results["mismatches"] == [] and results["scoping_violations"] == []


def test_core_runs_fit_the_free_quota(llm):
    llm.replies.update(spec_parser=CRITERIA, scope_creep_checker='{"results": []}',
                       spec_deviation_checker='{"verdict": "pass", "reason": ""}')
    scorer_scope_creep.run_scorer(core_only=True)
    scorer_spec_deviation.run_scorer(core_only=True)
    assert len(llm.calls) <= 20


def test_scope_scorer_accepts_bare_method_names(llm, monkeypatch):
    """The model may answer `push` for a function listed as `Stack.push`."""
    case = next(c for c in scorer_scope_creep.GOLDEN_SET if c["id"] == "case_07_class_with_requested_methods")
    monkeypatch.setattr(scorer_scope_creep, "GOLDEN_SET", [case])
    names = [n.split(".")[-1] for n in case["expected_verdicts"]]
    llm.replies.update(spec_parser=CRITERIA, scope_creep_checker=json.dumps(
        {"results": [{"function_name": n, "verdict": "in_scope", "justification": ""} for n in names]}))
    assert scorer_scope_creep.run_scorer()["accuracy"] == 1
    assert re.search(r"- Stack\.push\(self, x\)", llm.prompts[-1])


def test_a_stopped_eval_resumes_without_repeating_finished_cases(llm, monkeypatch, tmp_path):
    from eval import progress
    monkeypatch.setattr(progress, "FOLDER", tmp_path)
    cases = [c for c in scorer_scope_creep.GOLDEN_SET if "code" in c][:2]
    monkeypatch.setattr(scorer_scope_creep, "GOLDEN_SET", cases)
    llm.replies["spec_parser"] = CRITERIA
    answers = iter(['{"results": []}', RuntimeError("quota used up"), '{"results": []}'])
    llm.replies["scope_creep_checker"] = lambda prompt: next(answers)

    with pytest.raises(progress.QuotaReached):
        scorer_scope_creep.run_scorer(progress=progress.Progress("s"))
    assert scorer_scope_creep.run_scorer(progress=progress.Progress("s"))["cases"] == 2
    assert llm.calls.count("scope_creep_checker") == 3


@pytest.mark.parametrize("module", ["golden_set_claims", "golden_set_citations"])
def test_document_sets_have_20_labels_and_a_held_out_split(module):
    import importlib
    cases = importlib.import_module(f"eval.{module}").GOLDEN_SET
    labels = {s: sum(len(c.get("claims", [1])) for c in cases if c["split"] == s) for s in ("dev", "held_out")}
    assert sum(labels.values()) >= 20 and labels["held_out"] >= 10


def test_a_set_of_verdicts_can_be_positive():
    m = compute([row("contradicted", "unsupported"), row("supported", "supported")], {"contradicted", "unsupported"})
    assert (m["precision"], m["recall"], m["accuracy"]) == (1, 1, 0.5)
