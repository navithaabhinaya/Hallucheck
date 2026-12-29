"""
What happens when the model answers badly.

The other tests use a fake model that always answers in the right format, which
once hid a real bug: a small local model answered with valid JSON in the wrong
shape. Here every kind of model call gets every kind of bad answer. Each must
end as "unverified" with a reason, and never as a pass.
"""

import copy
import json

import pytest

from agents.orchestrator import run_pipeline
from documents.extract import Document
from documents.pipeline import check_claims
from services import findings as fmt

GOOD = {
    "spec_parser": {"criteria": [{"id": "c1", "description": "add two numbers", "kind": "function"}]},
    "scope_creep_checker": {"results": [
        {"function_name": "add", "verdict": "in_scope", "justification": "The spec asks for it."}]},
    "spec_deviation_checker": {"function_name": "add", "verdict": "pass", "reason": "It adds."},
    "claim_judge": {"results": [
        {"id": 1, "verdict": "supported", "quote": "The bridge opened in 1932.", "reason": "It says so."}]},
}
# Which check's findings depend on each call.
CHECK = {"spec_parser": "scope_creep", "scope_creep_checker": "scope_creep",
         "spec_deviation_checker": "spec_deviation", "claim_judge": "claims"}
TASKS = list(GOOD)


def item(answer: dict) -> dict:
    """The part of an answer that holds the verdict (or the criterion)."""
    return next((v[0] for v in answer.values() if isinstance(v, list)), answer)


def findings_for(llm, task: str, reply: str) -> list:
    llm.replies.update({name: json.dumps(answer) for name, answer in GOOD.items()})
    llm.replies[task] = reply
    if task == "claim_judge":
        state = check_claims("The bridge opened in 1932.", Document("s", ["The bridge opened in 1932."]))
        found = fmt.from_claims(state)
    else:
        state = run_pipeline("Write `add(a, b)`.", "def add(a, b):\n    return a + b\n")
        found = fmt.from_code(state)
    return [f for f in found if f.check == CHECK[task]]


def assert_unverified(found: list):
    assert [f.verdict for f in found] == ["unverified"]
    explanation = found[0].reason.partition(":")[2].strip()  # what follows "Unverified:" or "Uncertain:"
    assert len(explanation) > 15, f"no clear reason: {found[0].reason!r}"


@pytest.mark.parametrize("task", TASKS)
def test_a_good_answer_passes(llm, task):
    """Without this, the tests below could pass for the wrong reason."""
    assert [f.verdict for f in findings_for(llm, task, json.dumps(GOOD[task]))] == ["pass"]


BAD_TEXT = {
    "cut off": lambda good: good[:-4],
    "single quotes": lambda good: good.replace('"', "'"),
    "not JSON": lambda good: "The code looks fine to me, pass.",
    "text before": lambda good: "Sure, here is the result:\n" + good,
    "text after": lambda good: good + "\nEverything passes!",
    "text after a code block": lambda good: f"```json\n{good}\n```\nEverything passes!",
    "two answers": lambda good: good + good,
    "empty": lambda good: "",
    "only spaces": lambda good: " \n ",
    "empty code block": lambda good: "```json\n```",
    "empty object": lambda good: "{}",
    "null": lambda good: "null",
    "a list": lambda good: f"[{good}]",
}


@pytest.mark.parametrize("kind", BAD_TEXT)
@pytest.mark.parametrize("task", TASKS)
def test_broken_extra_or_empty_text_is_unverified(llm, task, kind):
    assert_unverified(findings_for(llm, task, BAD_TEXT[kind](json.dumps(GOOD[task]))))


@pytest.mark.parametrize("how", ["left out", "null", "blank", "a list"])
@pytest.mark.parametrize("task, field", [(t, f) for t in TASKS for f in item(GOOD[t])])
def test_a_missing_field_is_unverified(llm, task, field, how):
    answer = copy.deepcopy(GOOD[task])
    if how == "left out":
        del item(answer)[field]
    else:
        item(answer)[field] = {"null": None, "blank": " ", "a list": []}[how]
    assert_unverified(findings_for(llm, task, json.dumps(answer)))


@pytest.mark.parametrize("value", [[], {}, None, "pass", ["pass"], [None]])
@pytest.mark.parametrize("task", ["spec_parser", "scope_creep_checker", "claim_judge"])
def test_a_list_of_the_wrong_kind_is_unverified(llm, task, value):
    [name] = GOOD[task]
    assert_unverified(findings_for(llm, task, json.dumps({name: value})))


@pytest.mark.parametrize("task", TASKS)
def test_an_unknown_verdict_is_unverified(llm, task):
    answer = copy.deepcopy(GOOD[task])
    item(answer)["kind" if task == "spec_parser" else "verdict"] = "probably fine"
    assert_unverified(findings_for(llm, task, json.dumps(answer)))


@pytest.mark.parametrize("content", [None, 7, [], [{"type": "text", "text": None}], [{"type": "thinking"}]])
@pytest.mark.parametrize("task", TASKS)
def test_content_that_is_not_text_is_unverified(llm, task, content):
    assert_unverified(findings_for(llm, task, lambda prompt: content))


@pytest.mark.parametrize("task", TASKS)
def test_a_bad_answer_is_not_cached_so_a_retry_can_work(llm, task):
    answer = copy.deepcopy(GOOD[task])
    item(answer).popitem()
    assert_unverified(findings_for(llm, task, json.dumps(answer)))
    assert [f.verdict for f in findings_for(llm, task, json.dumps(GOOD[task]))] == ["pass"]


def test_one_bad_entry_does_not_spoil_the_others(llm):
    llm.replies["claim_judge"] = json.dumps({"results": [
        {"id": 1, "verdict": "supported"},
        {"id": 2, "verdict": "contradicted", "quote": "It cost 5 million.", "reason": "Another cost."}]})
    state = check_claims("The bridge opened in 1932. The bridge cost 9 million.",
                         Document("s", ["The bridge opened in 1932. It cost 5 million."]))
    assert sorted(f.verdict for f in fmt.from_claims(state)) == ["fail", "unverified"]
