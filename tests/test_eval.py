"""Phase 1 dataset work: split sizes, metrics, and scorers (Gemini mocked)."""

import json
import re
import subprocess
from pathlib import Path

import pytest

import config

from eval import golden_set_fabricated_api, golden_set_scope_creep, golden_set_spec_deviation
from eval import scorer_scope_creep, scorer_spec_deviation
from eval.metrics import compute, for_mlflow, print_results, summarise

SETS = [golden_set_fabricated_api.GOLDEN_SET, golden_set_scope_creep.GOLDEN_SET,
        golden_set_spec_deviation.GOLDEN_SET]
CRITERIA = json.dumps({"criteria": [{"id": "c1", "description": "the function", "kind": "function"}]})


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
                       spec_deviation_checker='{"function_name": "f", "verdict": "pass", "reason": "ok"}')
    scorer_scope_creep.run_scorer(core_only=True)
    scorer_spec_deviation.run_scorer(core_only=True)
    assert len(llm.calls) <= 20


def test_scope_scorer_accepts_bare_method_names(llm, monkeypatch):
    """The model may answer `push` for a function listed as `Stack.push`."""
    case = next(c for c in scorer_scope_creep.GOLDEN_SET if c["id"] == "case_07_class_with_requested_methods")
    monkeypatch.setattr(scorer_scope_creep, "GOLDEN_SET", [case])
    names = [n.split(".")[-1] for n in case["expected_verdicts"]]
    llm.replies.update(spec_parser=CRITERIA, scope_creep_checker=json.dumps(
        {"results": [{"function_name": n, "verdict": "in_scope", "justification": "asked"} for n in names]}))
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


def test_scores_of_an_older_version_are_never_shown(monkeypatch, tmp_path):
    from eval import results_file

    def result(version, model):
        return {"prompt_version": version, "model": model}

    monkeypatch.setattr(results_file, "PATH", tmp_path / "latest.json")
    current = result(config.PROMPT_VERSION, "ollama/x")
    (tmp_path / "latest.json").write_text(json.dumps(
        {"old": result("v1", "ollama/x"), "new": current, "lookup": result(None, None)}))
    (tmp_path / "benchmark_claims.json").write_text(json.dumps(result("v1", "ollama/x")))
    (tmp_path / "benchmark_code.json").write_text(json.dumps(current))
    assert set(results_file.load()) == {"new", "lookup"}
    assert set(results_file.load_benchmarks()) == {"code"}


def test_report_names_providers_without_scores():
    from eval.report import not_measured

    local = {"claims": {"model": "ollama/x"}, "citations": {"model": None}}
    assert "Gemini (`gemini-" in not_measured(local, {}) and "default" in not_measured(local, {})
    both = {**local, "scope_creep": {"model": "gemini/y"}}
    assert "Gemini" not in not_measured(both, {}) and "Groq" in not_measured(both, {})


def test_a_local_model_is_named_with_its_digest(monkeypatch):
    import types
    from services import llm as client

    tags = {"models": [{"name": "qwen3:4b", "digest": "359d7dd4bcdab3d8",
                        "details": {"parameter_size": "4.0B", "quantization_level": "Q4_K_M"}}]}
    monkeypatch.setattr(config, "LLM_PROVIDER", "ollama")
    monkeypatch.setattr(config, "MODEL_NAME", "qwen3:4b")
    monkeypatch.setattr(client.requests, "get", lambda *a, **k: types.SimpleNamespace(json=lambda: tags))
    assert client.exact_model() == "ollama/qwen3:4b (4.0B, Q4_K_M, digest 359d7dd4bcda)"


def test_context_counts_undecided_cases_and_the_answer_without_looking():
    from eval.metrics import context

    rows = [row("ok", "ok"), row("ok", "uncertain"), row("ok", "bad"), row("bad", "unverified"), row("bad", "MISSING")]
    c = context(rows, "bad")
    assert c["unverified"] == {"count": 3, "rate": 0.6, "on_problems": 2}
    assert (c["most_common"]["answer"], c["most_common"]["accuracy"], c["most_common"]["f1"]) == ("ok", 0.6, 0)
    assert round(c["flag_everything_f1"], 3) == round(4 / 7, 3)
    m = compute(rows, "bad")  # undecided problems are misses; undecided good items are no false alarms
    assert (m["false_negatives"], m["false_positives"], m["accuracy"]) == (2, 1, 0.2)


def test_a_tie_uses_the_harder_baseline():
    from eval.metrics import context

    b = context([row("ok", "ok"), row("bad", "bad")], "bad")["most_common"]
    assert b["answer"] == "bad" and round(b["f1"], 3) == 0.667


def test_report_examples_include_every_kind_of_mistake():
    from eval.metrics import examples

    assert examples(list("abcdef"), list("XY"), ["u"]) == ["a", "b", "X", "Y", "u"]
    assert examples(["a"], list("VWXYZ"), []) == ["a", "V", "W", "X", "Y"]
    assert examples([], [], ["u"]) == ["u"]


def test_committed_results_hold_only_a_few_short_dataset_excerpts():
    """The benchmark datasets themselves must stay out of the repo."""
    def texts(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, (dict, list)):
            for v in value.values() if isinstance(value, dict) else value:
                yield from texts(v)

    for path in Path("eval/results").glob("*.json"):
        if path.name == "latest.json":
            continue  # our own cases
        result = json.loads(path.read_text())
        assert "wrong" not in result and len(result.get("mistakes", {}).get("examples", [])) <= 5, path
        assert all(len(t) <= 230 for t in texts(result)), path
    tracked = subprocess.run(["git", "ls-files", "data"], capture_output=True, text=True).stdout.split()
    assert all(p.startswith("data/sample_docs/") for p in tracked)


def test_a_score_no_better_than_guessing_is_called_that():
    from eval.report import verdict_on

    def result(low, high):
        return {"ci95": {"f1": [low, high]}, "most_common": {"f1": 0.0}, "flag_everything_f1": 0.667}

    assert "better than" in verdict_on(result(0.7, 0.8)) and "**" not in verdict_on(result(0.7, 0.8))
    assert "not shown to be better" in verdict_on(result(0.6, 0.8))
    assert "worse than" in verdict_on(result(0.3, 0.5))


def test_a_new_version_of_one_check_keeps_the_scores_of_the_others(monkeypatch, tmp_path):
    from eval import progress, results_file

    assert config.version_of("spec_deviation") != config.version_of("claims") == config.PROMPT_VERSION
    monkeypatch.setattr(results_file, "PATH", tmp_path / "latest.json")
    same = {"prompt_version": config.PROMPT_VERSION}
    (tmp_path / "latest.json").write_text(json.dumps({"claims": same, "scope_creep": same, "spec_deviation": same}))
    (tmp_path / "benchmark_code.json").write_text(json.dumps({**same, "check": "spec_deviation"}))
    (tmp_path / "benchmark_claims.json").write_text(json.dumps({**same, "check": "claims"}))
    assert set(results_file.load()) == {"claims", "scope_creep"}
    assert set(results_file.load_benchmarks()) == {"claims"}
    assert progress.Progress("spec_deviation").path != progress.Progress("claims").path
    assert progress.Progress("ragtruth").path.name.endswith(f"{config.PROMPT_VERSION}.jsonl")


def test_every_spec_deviation_verdict_is_accounted_for(llm, monkeypatch):
    llm.replies["spec_deviation_checker"] = '{"function_name": "f", "verdict": "pass", "reason": "ok"}'
    results = scorer_spec_deviation.run_scorer()
    assert sum(results["method_counts"].values()) == results["total"] == 31
    assert results["method_counts"]["parser"] == 1


def test_the_spec_judge_may_answer_with_1000_tokens(monkeypatch, llm):
    from agents.spec_deviation_checker import run_llm_judge

    seen = []
    monkeypatch.setattr("services.llm._send", lambda m, task, max_tokens, schema: seen.append(max_tokens) or "{}")
    run_llm_judge("f", "def f(): ...", "spec")
    assert seen == [1000]
