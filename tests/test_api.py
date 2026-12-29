"""Phase 4: the API, with the real pipelines and a fake LLM."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from agents import orchestrator
from api import runs
from api.main import app
from services import store

SPEC, CODE = "Write `add(a, b)`.", "import json\ndef add(a, b):\n    return json.make_magic(a, b)\n"


@pytest.fixture
def client():
    with TestClient(app, base_url="http://127.0.0.1") as c:
        yield c


@pytest.fixture
def working(llm):
    llm.replies.update(
        spec_parser='{"criteria": [{"id": "c1", "description": "the function", "kind": "function"}]}',
        scope_creep_checker='{"results": [{"function_name": "add", "verdict": "in_scope", "justification": "asked"}]}',
        spec_deviation_checker='{"function_name": "add", "verdict": "uncertain", "reason": "hm"}')
    return llm


def finished(client, response):
    assert response.status_code == 202, response.text
    for _ in range(200):
        run = client.get(f"/runs/{response.json()['run_id']}").json()
        if run["status"] not in ("queued", "running"):
            return run
        time.sleep(0.05)
    raise AssertionError("the run did not finish")


def test_code_check_end_to_end(client, working):
    run = finished(client, client.post("/checks/code", json={"spec": SPEC, "code": CODE}))
    assert run["status"] == "done" and run["errors"] == []
    assert run["counts"] == {"fail": 1, "unsupported": 0, "unverified": 1, "pass": 2}
    assert run["findings"][0]["target"] == "json.make_magic()"
    assert run["findings"][0]["location"]["line"] == 3
    assert run["llm_calls"] == 3 and run["latency_ms"] >= 0 and run["model"] == "gemini/test-model"
    trace = client.get(f"/runs/{run['id']}/trace").json()
    assert [s["name"] for s in trace["steps"]] == [
        "analyze_code", "parse_spec", "fabricated_api", "scope_creep", "spec_deviation"]


def test_one_crashing_checker_gives_a_partial_run(client, working, monkeypatch):
    monkeypatch.setattr(orchestrator, "check_scope_creep", lambda *a: 1 / 0)
    run = finished(client, client.post("/checks/code", json={"spec": SPEC, "code": CODE}))
    assert run["status"] == "partial" and [e["check"] for e in run["errors"]] == ["scope_creep"]
    assert run["counts"]["fail"] == 1


def test_a_crashing_pipeline_is_failed_not_stuck(client, monkeypatch):
    monkeypatch.setattr("api.main.run_pipeline", lambda *a: 1 / 0)
    run = finished(client, client.post("/checks/code", json={"spec": SPEC, "code": CODE}))
    assert run["status"] == "failed" and "crashed" in run["errors"][0]["message"]


def test_claims_with_an_uploaded_source(client, llm):
    llm.replies["claim_judge"] = json.dumps({"results": [
        {"id": 1, "verdict": "contradicted", "quote": "opened in 1932", "reason": "wrong year"}]})
    run = finished(client, client.post("/checks/claims", data={"text": "The bridge opened in 1950."},
                                       files={"source": ("s.txt", b"The bridge opened in 1932.")}))
    [finding] = run["findings"]
    assert (finding["verdict"], finding["evidence"]) == ("fail", "opened in 1932")
    assert finding["location"]["line"] is None  # only pasted text is shown by line


def paste(client, source: bytes):
    return client.post("/checks/claims", data={"text": "The bridge opened in 1950.", "source_pasted": "true"},
                       files={"source": ("pasted.txt", source)})


def test_a_pasted_source_gives_line_numbers(client, llm):
    llm.replies["claim_judge"] = json.dumps({"results": [
        {"id": 1, "verdict": "contradicted", "quote": "opened in 1932", "reason": "wrong year"}]})
    run = finished(client, paste(client, "The bridgé.\n\nThe bridge\nopened in 1932.".encode()))
    [finding] = run["findings"]
    assert (finding["verdict"], finding["evidence"]) == ("fail", "opened in 1932")
    assert (finding["location"]["line"], finding["location"]["page"]) == (4, None)


@pytest.mark.parametrize("source", [b"", b" \n\t\n ", "\u00a0\n".encode()])
def test_a_blank_pasted_source_is_no_source(client, source):
    run = finished(client, paste(client, source))
    assert "No source document was given" in run["findings"][0]["reason"]
    assert run["model"] is None and run["llm_calls"] == 0


def test_a_pasted_source_has_the_size_limit_of_a_file(client, monkeypatch):
    # Over 1 MB, where a plain form field would already be refused.
    large = finished(client, paste(client, b"Penguins eat krill.\n" * 60_000))
    assert large["status"] == "done"
    monkeypatch.setattr("config.MAX_UPLOAD_BYTES", 2**20)
    response = paste(client, b"x" * (2**20 + 1))
    assert response.status_code == 422 and "pasted source is larger than 1 MB" in response.json()["detail"]


def test_claims_without_a_source_use_no_model(client):
    run = finished(client, client.post("/checks/claims", data={"text": "The bridge opened in 1950."}))
    assert run["counts"]["unverified"] == 1 and run["model"] is None and run["llm_calls"] == 0


def test_citations(client, monkeypatch):
    monkeypatch.setattr("documents.citations.get_json", lambda *a, **k: None)
    run = finished(client, client.post("/checks/citations", json={"text": "See 10.1234/nope"}))
    assert run["counts"]["unsupported"] == 1


@pytest.mark.parametrize("path, options, message", [
    ("/checks/code", {"json": {"spec": "", "code": "x"}}, "spec"),
    ("/checks/code", {"json": {"spec": "x", "code": "x", "checks": ["nope"]}}, "checks"),
    ("/checks/code", {"json": {"spec": "x", "code": "x", "checks": []}}, "checks"),
    ("/checks/code", {"json": {"spec": "x", "code": "x" * 100_001}}, "code"),
    ("/checks/code", {"json": {"spec": "x", "code": "x", "test_cases": [{"args": [1]}]}}, "test_cases"),
    ("/checks/claims", {"data": {"text": "x"}, "files": {"source": ("a.exe", b"MZ")}}, "Unsupported file type"),
    ("/checks/claims", {"data": {"text": "x"}, "files": {"source": ("a.pdf", b"junk")}}, "could not be read"),
])
def test_bad_input_is_a_clear_422(client, path, options, message):
    response = client.post(path, **options)
    assert response.status_code == 422 and message in response.json()["detail"]


def test_oversized_upload_is_refused(client):
    response = client.post("/checks/claims", data={"text": "x"}, files={"source": ("a.txt", b"x" * 13 * 2**20)})
    assert response.status_code == 413


def test_history_can_be_listed_and_deleted(client, working):
    run = finished(client, client.post("/checks/code", json={"spec": SPEC, "code": CODE}))
    [listed] = client.get("/runs").json()
    assert listed["id"] == run["id"] and listed["title"] == SPEC and "findings" not in listed
    assert client.delete(f"/runs/{run['id']}").status_code == 204
    assert client.get(f"/runs/{run['id']}").status_code == 404
    assert client.delete(f"/runs/{run['id']}").status_code == 404


def test_other_websites_and_hosts_are_refused(client):
    assert client.post("/checks/citations", json={"text": "x"}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/runs", headers={"Host": "evil.example"}).status_code == 400
    allowed = client.get("/runs", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_health_never_reveals_the_key(client, monkeypatch):
    monkeypatch.setattr("config.GEMINI_API_KEY", "very-secret-value")
    response = client.get("/health")
    assert response.json()["llm"]["ready"] and "very-secret-value" not in response.text


def test_cache_can_be_cleared(client):
    store.cache_put("llm", "k", {"a": 1})
    assert client.delete("/cache").json() == {"deleted": 1}


def test_runs_cut_off_by_a_restart_are_marked_failed(client):
    store.save_run({"id": "x", "kind": "code", "status": "running", "created_at": "2026", "errors": []})
    runs.mark_interrupted()
    assert store.get_run("x")["status"] == "failed"


def test_api_only_listens_locally():
    import config
    assert config.API_HOST == "127.0.0.1"
