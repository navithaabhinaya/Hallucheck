"""Shared fixtures. No test may reach Gemini or the network."""

import pytest
import requests
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

LLM_MODULES = ("spec_parser", "scope_creep_checker", "spec_deviation_checker")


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
    Fake Gemini. Tests set llm.replies[module] to a string or an exception.
    A call with no reply configured fails the test's checker loudly.
    """
    class Gemini:
        def __init__(self):
            self.replies = {}
            self.calls = []
            self.prompts = []

    gemini = Gemini()

    def make(module):
        def reply(prompt):
            gemini.calls.append(module)
            gemini.prompts.append(prompt.to_string())
            outcome = gemini.replies.get(module, RuntimeError(f"no fake reply for {module}"))
            if isinstance(outcome, Exception):
                raise outcome
            return AIMessage(content=outcome)
        return lambda **kwargs: RunnableLambda(reply)

    for module in LLM_MODULES:
        monkeypatch.setattr(f"agents.{module}.ChatGoogleGenerativeAI", make(module))
    return gemini
