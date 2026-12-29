"""Shared fixtures. No test may reach Gemini or the network."""

import pytest
import requests

import config
from sandbox import client, runner


class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code


@pytest.fixture(autouse=True)
def pypi(monkeypatch):
    """
    Fake PyPI. Tests set pypi["name"] = 200 / 403 / an exception; anything
    not listed is a 404. pypi.asked records which names were looked up.
    """
    class Index(dict):
        asked = []

    index = Index()
    index.asked = []

    def fake_get(url, **kwargs):
        assert url.startswith("https://pypi.org/pypi/"), f"unexpected network call: {url}"
        name = url.split("/")[4]
        index.asked.append(name)
        outcome = index.get(name, 404)
        if isinstance(outcome, Exception):
            raise outcome
        return FakeResponse(outcome)

    def blocked(*args, **kwargs):
        raise AssertionError("test tried to use the real network")

    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.setattr(requests.sessions.Session, "request", blocked)
    return index


@pytest.fixture(autouse=True)
def llm(monkeypatch):
    """
    Fake LLM. Tests set llm.replies[task] to a string, an exception, or a
    function of the prompt. A task with no reply behaves like a lost connection.
    """
    class FakeLLM:
        def __init__(self):
            self.replies, self.calls, self.prompts = {}, [], []

        def send(self, messages, task, max_tokens=None, schema=None):
            prompt = "\n".join(m.content for m in messages)
            self.calls.append(task)
            self.prompts.append(prompt)
            reply = self.replies.get(task, RuntimeError(f"no fake reply for {task}"))
            if callable(reply):
                reply = reply(prompt)
            if isinstance(reply, Exception):
                raise reply
            return reply

    fake = FakeLLM()
    monkeypatch.setattr("services.llm._send", fake.send)
    monkeypatch.setattr("services.llm.time.sleep", lambda seconds: None)
    monkeypatch.setattr(config, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(config, "MODEL_NAME", "test-model")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    return fake


@pytest.fixture(autouse=True)
def data_dir(monkeypatch, tmp_path_factory):
    path = tmp_path_factory.mktemp("home")
    monkeypatch.setattr(config, "DATA_DIR", path)
    return path


@pytest.fixture(autouse=True)
def sandbox(request, monkeypatch):
    """Run test cases in-process: unit tests only execute our own code. Tests
    marked `sandbox` use the real container."""
    if request.node.get_closest_marker("sandbox"):
        return

    def run_function(code, function, cases):
        return runner.execute({"code": code, "function": function, "cases": [
            {"args": repr(tuple(a)), "kwargs": repr(k), "expected": repr(e)} for a, k, e in cases
        ]})

    monkeypatch.setattr(client, "run_function", run_function)
