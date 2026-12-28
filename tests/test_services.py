"""LLM client, cache, run tracing and library introspection."""

import json

import pytest
from langchain_core.prompts import ChatPromptTemplate

import config
from agents import fabricated_api_checker as api_checker
from agents.orchestrator import run_pipeline
from services import llm as llm_service
from services import store
from services.runtime import RunContext, use_run

PROMPT = ChatPromptTemplate.from_messages([("human", "{x}")])


class HTTPError(Exception):
    def __init__(self, status_code):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


def ask(x="hi"):
    return llm_service.ask_json(PROMPT, {"x": x}, task="t")


def test_answers_are_cached_per_prompt_model_and_version(llm, monkeypatch):
    llm.replies["t"] = '{"a": 1}'
    assert ask() == ask() == {"a": 1}
    assert len(llm.calls) == 1
    monkeypatch.setattr(config, "PROMPT_VERSION", "other")
    ask()
    monkeypatch.setattr(config, "MODEL_NAME", "other")
    ask()
    assert len(llm.calls) == 3


def test_evals_can_bypass_the_cache(llm):
    llm.replies["t"] = '{"a": 1}'
    ask()
    with use_run(RunContext(use_cache=False)) as run:
        ask()
    assert len(llm.calls) == 2 and run.llm_calls == 1


@pytest.mark.parametrize("error, attempts", [
    (HTTPError(429), 3), (HTTPError(503), 3), (TimeoutError(), 3), (HTTPError(400), 1), (HTTPError(404), 1),
])
def test_only_temporary_failures_are_retried(llm, error, attempts):
    llm.replies["t"] = error
    with pytest.raises(llm_service.LLMUnavailable):
        ask()
    assert len(llm.calls) == attempts
    assert store.cache_size() == 0


def test_after_one_outage_the_rest_of_the_run_fails_fast(llm):
    llm.replies["t"] = HTTPError(429)
    with use_run(RunContext()):
        for _ in range(3):
            with pytest.raises(llm_service.LLMUnavailable):
                ask()
    assert len(llm.calls) == 3


def test_missing_key_is_explained_without_a_call(llm, monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", None)
    with pytest.raises(llm_service.LLMUnavailable, match="GEMINI_API_KEY is not set"):
        ask()
    assert llm.calls == []


@pytest.mark.parametrize("text", ["not json", "[1]", ""])
def test_bad_output_is_not_cached(llm, text):
    llm.replies["t"] = text
    with pytest.raises(llm_service.LLMBadOutput):
        ask()
    assert store.cache_size() == 0


def test_fenced_json_and_content_blocks_are_accepted(llm):
    llm.replies["t"] = '```json\n{"a": 1}\n```'
    assert ask() == {"a": 1}
    assert llm_service._extract_text([{"type": "text", "text": "x"}, "y"]) == "xy"


@pytest.mark.parametrize("provider", ["gemini", "groq", "ollama"])
def test_every_provider_builds_a_client(monkeypatch, provider):
    monkeypatch.setattr(config, "LLM_PROVIDER", provider)
    monkeypatch.setattr(config, "GROQ_API_KEY", "k")
    assert llm_service.missing_setup() is None
    assert llm_service._chat_model() is not None


def test_llm_outage_means_unverified_plus_an_error_and_other_checks_survive(llm):
    state = run_pipeline("Write `add(a, b)`.", "import json\ndef add(a, b):\n    return json.dumps(a + b)")
    assert {r.verdict for r in state["scope_results"]} == {"uncertain"}
    assert {r.verdict for r in state["deviation_results"]} == {"uncertain"}
    assert state["scope_creep_error"] and state["spec_deviation_error"]
    assert [r.verdict.value for r in state["import_results"]] == ["real"]


def test_trace_counts_calls_per_step_across_worker_threads(llm):
    llm.replies.update(
        spec_parser='{"criteria": [{"id": "c1", "description": "the function", "kind": "function"}]}',
        scope_creep_checker='{"results": [{"function_name": "f", "verdict": "in_scope", "justification": "asked"}]}',
        spec_deviation_checker='{"function_name": "f", "verdict": "pass", "reason": "ok"}')
    with use_run(RunContext()) as run:
        run_pipeline("Write `f()`.", "def f(): ...")
    steps = {s["name"]: s for s in run.trace()}
    assert {n: s["llm_calls"] for n, s in steps.items()} == {
        "analyze_code": 0, "parse_spec": 1, "fabricated_api": 0, "scope_creep": 1, "spec_deviation": 1}
    assert {s["status"] for s in steps.values()} == {"done"} and run.llm_calls == 3


def test_only_chosen_checks_run(llm):
    with use_run(RunContext()) as run:
        state = run_pipeline("s", "import json", checks=["fabricated_api"])
    assert [s.name for s in run.steps] == ["analyze_code", "fabricated_api"]
    assert llm.calls == [] and state["scope_results"] is None


def test_lookups_are_cached_but_failures_are_not(pypi):
    pypi["real_zz"] = 200
    pypi["down_zz"] = 503
    for _ in range(2):
        assert api_checker.check_pypi("real_zz") is True
        assert api_checker.check_pypi("down_zz") is None
    assert pypi.asked == ["real_zz", "down_zz", "down_zz"]


def test_hanging_library_is_unverified_and_keeps_earlier_answers(monkeypatch, tmp_path):
    """A library that hangs on import must not hang HalluCheck."""
    worker = tmp_path / "introspect_worker.py"
    worker.write_text("import json, sys, time\nprint(json.dumps(['json.dumps', True, 'ok']), flush=True)\ntime.sleep(60)")
    monkeypatch.setattr(api_checker, "__file__", str(worker))
    monkeypatch.setattr(api_checker, "INTROSPECTION_TIMEOUT_SECONDS", 1)
    answers = api_checker.resolve_paths(["json.dumps", "json.loads"])
    assert answers["json.dumps"][0] is True and answers["json.loads"][0] is None


def test_library_that_prints_or_opens_things_is_harmless():
    assert api_checker.resolve_paths(["this.s", "json.dumps"])["json.dumps"][0] is True


def test_ollama_must_answer_the_claim_judge_in_the_right_shape(monkeypatch):
    """A small local model copied its JSON input back, so every claim was unverified."""
    from documents.judge import answer_schema
    from services import llm as client

    monkeypatch.setattr(config, "LLM_PROVIDER", "ollama")
    schema = answer_schema(3)
    ids = [item["properties"]["id"]["const"] for item in schema["properties"]["results"]["prefixItems"]]
    assert ids == [1, 2, 3]
    assert client._chat_model(schema=schema).format == schema
    assert client._chat_model().format == "json"


def test_every_model_call_fixes_the_shape_of_its_answer(monkeypatch, llm):
    schemas, send = {}, llm.send

    def spy(messages, task, max_tokens=None, schema=None):
        schemas[task] = schema
        return send(messages, task)

    monkeypatch.setattr("services.llm._send", spy)
    # Without a reply, one failed call would stop the calls after it.
    llm.replies.update(dict.fromkeys(["scope_creep_checker", "spec_deviation_checker", "claim_judge"], "{}"),
                       spec_parser='{"criteria": [{"id": "c1", "description": "the function", "kind": "function"}]}')
    run_pipeline("Write `add(a, b)`.", "def add(a, b):\n    return a + b\n\ndef extra():\n    pass\n")
    from documents.extract import Document
    from documents.pipeline import check_claims
    check_claims("The bridge opened in 1932.", Document("s", ["The bridge opened in 1932."]))
    assert set(schemas) == {"spec_parser", "scope_creep_checker", "spec_deviation_checker", "claim_judge"}
    assert all(schemas.values())
    names = [r["properties"]["function_name"]["const"] for r in
             schemas["scope_creep_checker"]["properties"]["results"]["prefixItems"]]
    assert names == ["add", "extra"]
