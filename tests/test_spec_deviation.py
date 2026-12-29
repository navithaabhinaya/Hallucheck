"""Phase 1 items 5 and 6: which functions are judged, and what the judge sees."""

import json

from agents.code_analyzer import analyze_code
from agents.spec_deviation_checker import TestCase as Case
from agents.spec_deviation_checker import _extract_function_source, check_spec_deviation

PASS = json.dumps({"function_name": "x", "verdict": "pass", "reason": "ok"})


def deviation(spec, code, cases=None):
    results = check_spec_deviation(spec, analyze_code(code).functions, code, cases)
    return {r.function_name: r for r in results}


# --- item 5: whole identifiers ---

def test_substring_of_a_word_is_not_a_request(llm):
    llm.replies["spec_deviation_checker"] = PASS
    results = deviation("Write `find_target(xs)`.", "def find_target(xs): ...\ndef get(): ...")
    assert set(results) == {"find_target"}


def test_part_of_a_longer_identifier_is_not_a_request(llm):
    llm.replies["spec_deviation_checker"] = PASS
    results = deviation("Write `add_all(xs)`.", "def add_all(xs): ...\ndef add(a, b): ...")
    assert set(results) == {"add_all"}


# --- item 6: source extraction ---

CODE = '''import functools

@functools.lru_cache
def first(a,
          b=")"):
    text = """
not indented
"""
    return text

async def fetch(url):
    return url

class Stack:
    def push(self, x):
        self.items.append(x)

class Queue:
    def push(self, x):
        self.items.insert(0, x)
'''


def test_async_function_is_extracted_alone():
    assert _extract_function_source(CODE, "fetch") == "async def fetch(url):\n    return url"


def test_decorator_and_multiline_string_are_kept():
    source = _extract_function_source(CODE, "first")
    assert source.startswith("@functools.lru_cache\ndef first(")
    assert source.endswith("return text")


def test_method_is_extracted_from_the_right_class():
    source = _extract_function_source(CODE, "Queue.push")
    assert source == "def push(self, x):\n    self.items.insert(0, x)"


def test_async_function_is_awaited_by_test_execution():
    case = Case(function_name="double", args=(2,), kwargs={}, expected_output=4)
    result = deviation("Write `double(x)`.", "async def double(x):\n    return x * 2", [case])["double"]
    assert (result.verdict, result.method) == ("pass", "test_execution")


def test_method_goes_to_the_judge_not_to_a_false_failure(llm):
    llm.replies["spec_deviation_checker"] = PASS
    code = "class Stack:\n    def push(self, x):\n        self.items.append(x)"
    case = Case(function_name="push", args=(1,), kwargs={}, expected_output=None)
    result = deviation("Write a class Stack with `push(x)`.", code, [case])["Stack.push"]
    assert (result.verdict, result.method) == ("pass", "llm_judge")


def test_judge_sees_the_helpers_a_function_uses_and_nothing_else(llm):
    llm.replies["spec_deviation_checker"] = PASS
    deviation("Write `area(r)`.", "import math\nPI = math.pi\ndef square(x): return x * x\n"
                                  "def area(r): return PI * square(r)\ndef unrelated(): return 'zzz'")
    prompt = llm.prompts[-1]
    assert "import math" in prompt and "PI = math.pi" in prompt and "def square" in prompt
    assert "zzz" not in prompt
