"""Phase 1 items 8 and 9: syntax errors and exit codes."""

import json
import sys

import pytest

import cli
from agents.orchestrator import run_pipeline

SPEC = "Write a function `add(a, b)` that returns the sum."
GOOD = "def add(a, b):\n    return a + b\n"
CRITERIA = json.dumps({"criteria": [{"id": "c1", "description": "add", "kind": "function"}]})
JUDGE_PASS = json.dumps({"function_name": "add", "verdict": "pass", "reason": "ok"})
JUDGE_FAIL = json.dumps({"function_name": "add", "verdict": "fail", "reason": "wrong"})


def scope(verdict):
    return json.dumps({"results": [{"function_name": "add", "verdict": verdict, "justification": "j"}]})


@pytest.fixture
def run_cli(tmp_path, monkeypatch, capsys):
    def run(code, *extra):
        (tmp_path / "spec.txt").write_text(SPEC)
        (tmp_path / "code.py").write_text(code)
        monkeypatch.setattr(sys, "argv", [
            "cli.py", "--spec", str(tmp_path / "spec.txt"), "--code", str(tmp_path / "code.py"), *extra,
        ])
        with pytest.raises(SystemExit) as stop:
            cli.main()
        return stop.value.code, capsys.readouterr().out
    return run


@pytest.fixture
def clean(llm):
    llm.replies.update(spec_parser=CRITERIA, scope_creep_checker=scope("in_scope"),
                       spec_deviation_checker=JUDGE_PASS)
    return llm


# --- item 8 ---

def test_syntax_error_is_reported_and_skips_every_checker(llm, pypi):
    state = run_pipeline(SPEC, "import fake_pkg\ndef add(:\n")
    assert "line 2" in state["syntax_error"]
    assert llm.calls == [] and pypi.asked == []


def test_syntax_error_exits_1_and_is_printed(run_cli):
    code, out = run_cli("def add(:\n")
    assert code == 1
    assert "syntax error" in out.lower()


# --- item 9 ---

def test_clean_code_exits_0(clean, run_cli):
    assert run_cli(GOOD)[0] == 0


def test_scope_creep_exits_1(clean, run_cli):
    clean.replies["scope_creep_checker"] = scope("scope_creep")
    assert run_cli(GOOD)[0] == 1


def test_fabricated_api_exits_1(clean, run_cli):
    assert run_cli("import json\ndef add(a, b):\n    return json.make_magic(a, b)\n")[0] == 1


def test_deviation_exits_1(clean, run_cli):
    clean.replies["spec_deviation_checker"] = JUDGE_FAIL
    assert run_cli(GOOD)[0] == 1


def test_checker_error_exits_2(clean, run_cli):
    clean.replies["scope_creep_checker"] = RuntimeError("429 quota")
    code, out = run_cli(GOOD)
    assert code == 2 and "429 quota" in out


def test_spec_parser_error_exits_2_and_keeps_deterministic_results(clean, run_cli):
    clean.replies["spec_parser"] = RuntimeError("429 quota")
    code, out = run_cli("import json\n" + GOOD + "json.dumps({})\n")
    assert code == 2 and "json.dumps" in out


def test_failure_wins_over_checker_error(clean, run_cli):
    clean.replies["scope_creep_checker"] = RuntimeError("429 quota")
    clean.replies["spec_deviation_checker"] = JUDGE_FAIL
    assert run_cli(GOOD)[0] == 1


def test_unverified_alone_exits_0_and_is_counted(clean, run_cli):
    clean.replies["scope_creep_checker"] = scope("uncertain")
    code, out = run_cli("from . import helper\ndef add(a, b):\n    return a.plus(b)\n")
    assert code == 0
    # The relative import and the uncertain scope verdict.
    # `a.plus` is a method on a variable: listed as not checked, not counted.
    assert "Unverified results: 2" in out
    assert "not checked: a.plus" in out


def test_json_output_carries_the_same_facts(clean, run_cli):
    code, out = run_cli("def add(:\n", "--json")
    report = json.loads(out)
    assert code == report["exit_code"] == 1
    assert report["syntax_error"]
    assert [f["check"] for f in report["findings"]] == ["syntax"]


def test_bad_test_case_file_is_a_tool_error(clean, run_cli, tmp_path):
    bad = tmp_path / "cases.json"
    bad.write_text("{not json")
    assert run_cli(GOOD, "--test-cases", str(bad))[0] == 2


def test_fabricated_api_check_needs_no_spec(tmp_path, monkeypatch, capsys, llm):
    (tmp_path / "code.py").write_text("import json\njson.make_magic()\n")
    monkeypatch.setattr(sys, "argv", ["cli.py", "--code", str(tmp_path / "code.py"), "--checks", "fabricated_api"])
    with pytest.raises(SystemExit) as stop:
        cli.main()
    assert stop.value.code == 1 and llm.calls == []


def test_other_checks_ask_for_the_spec(tmp_path, monkeypatch, capsys):
    (tmp_path / "code.py").write_text("x = 1\n")
    monkeypatch.setattr(sys, "argv", ["cli.py", "--code", str(tmp_path / "code.py")])
    with pytest.raises(SystemExit) as stop:
        cli.main()
    assert stop.value.code == 2 and "--spec is required" in capsys.readouterr().err
