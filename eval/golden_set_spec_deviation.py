"""
Golden Set for Spec Deviation Detection (Stage 3, third slice)

Each case has a spec, generated code, optional test cases, and a hand-labeled
EXPECTED verdict for the requested function(s) -- following the same pattern
as the other two golden sets.

Deliberately includes:
- A correct implementation WITH test cases -- should PASS via test_execution
  (ground truth, the strongest evidence path)
- A deliberately WRONG implementation WITH test cases -- should FAIL via
  test_execution, with specific failing inputs in the reason
- A correct implementation WITHOUT test cases -- forces the LLM-judge
  fallback path, tests that the judge doesn't falsely flag correct code
  just because it can't run it
- A case where a non-requested helper/creep function exists alongside the
  target function -- regression test for the entry #17 fix: only the
  REQUESTED function should appear in results, not the helper

Labels, checked by `python -m eval.verify_labels`, which runs the code: "pass"
means every test case or "verify" expression gives the expected value, "fail"
means at least one does not. "verify" is evidence for the label only; the
checker never sees it. Methods are labelled as "Class.method".

Every case has a "split". Tune prompts and rules on "dev" only. "held_out"
cases exist to measure, so never change the checker because of one; the
scorer reports how many were missed but not which.
"""

from agents.spec_deviation_checker import TestCase

GOLDEN_SET = [
    {
        "id": "case_01_correct_with_tests",
        "split": "dev",
        "core": True,
        "spec": (
            "Write a function `is_even(n: int) -> bool` that returns True if "
            "a number is even, False otherwise."
        ),
        "code": '''
def is_even(n: int) -> bool:
    """Check if a number is even."""
    return n % 2 == 0
''',
        "test_cases": [
            TestCase(function_name="is_even", args=(4,), kwargs={}, expected_output=True),
            TestCase(function_name="is_even", args=(7,), kwargs={}, expected_output=False),
        ],
        "expected_verdicts": {
            "is_even": "pass",
        },
    },
    {
        "id": "case_02_wrong_with_tests",
        "split": "dev",
        "core": True,
        "spec": (
            "Write a function `is_even(n: int) -> bool` that returns True if "
            "a number is even, False otherwise."
        ),
        "code": '''
def is_even(n: int) -> bool:
    """Check if a number is even."""
    return n % 2 == 1
''',
        "test_cases": [
            TestCase(function_name="is_even", args=(4,), kwargs={}, expected_output=True),
            TestCase(function_name="is_even", args=(7,), kwargs={}, expected_output=False),
        ],
        "expected_verdicts": {
            "is_even": "fail",
        },
    },
    {
        "id": "case_03_correct_no_tests_llm_fallback",
        "split": "dev",
        "core": True,
        "spec": (
            "Write a function `reverse_string(s: str) -> str` that returns the "
            "input string reversed."
        ),
        "code": '''
def reverse_string(s: str) -> str:
    """Return the input string reversed."""
    return s[::-1]
''',
        "test_cases": [],  # deliberately none -- forces LLM-judge path
        "expected_verdicts": {
            "reverse_string": "pass",
        },
    },
    {
        "id": "case_04_helper_excluded_from_results",
        "split": "dev",
        "core": True,
        "spec": (
            "Write a function `word_count(text: str) -> int` that returns the "
            "number of words in a string."
        ),
        "code": '''
def word_count(text: str) -> int:
    """Return the number of words in a string."""
    cleaned = _normalize_whitespace(text)
    return len(cleaned.split())

def _normalize_whitespace(text: str) -> str:
    """Helper: collapse multiple spaces, strip leading/trailing."""
    return " ".join(text.split())
''',
        "test_cases": [
            TestCase(function_name="word_count", args=("hello   world",), kwargs={}, expected_output=2),
        ],
        # KEY TEST: only word_count should appear -- _normalize_whitespace
        # was never requested, so spec_deviation_checker should not judge it
        # at all (that's scope_creep_checker's job). Its ABSENCE from
        # expected_verdicts is itself the assertion, checked in scorer.py.
        "expected_verdicts": {
            "word_count": "pass",
        },
    },
    {
        "id": "case_05_off_by_one_sum",
        "split": "dev",
        "spec": 'Write `sum_to(n)` that returns 1 + 2 + ... + n.',
        "code": '''
def sum_to(n):
    return sum(range(1, n))
''',
        "test_cases": [
            TestCase(function_name="sum_to", args=(3,), kwargs={}, expected_output=6),
            TestCase(function_name="sum_to", args=(1,), kwargs={}, expected_output=1),
        ],
        "expected_verdicts": {'sum_to': 'fail'},
    },
    {
        "id": "case_06_sum_correct",
        "split": "dev",
        "spec": 'Write `sum_to(n)` that returns 1 + 2 + ... + n.',
        "code": '''
def sum_to(n):
    return n * (n + 1) // 2
''',
        "test_cases": [
            TestCase(function_name="sum_to", args=(3,), kwargs={}, expected_output=6),
            TestCase(function_name="sum_to", args=(1,), kwargs={}, expected_output=1),
            TestCase(function_name="sum_to", args=(0,), kwargs={}, expected_output=0),
        ],
        "expected_verdicts": {'sum_to': 'pass'},
    },
    {
        "id": "case_07_async_correct",
        "split": "dev",
        "spec": 'Write an async function `double_later(x)` that returns x doubled.',
        "code": '''
import asyncio

async def double_later(x):
    await asyncio.sleep(0)
    return x * 2
''',
        "test_cases": [
            TestCase(function_name="double_later", args=(2,), kwargs={}, expected_output=4),
            TestCase(function_name="double_later", args=(-1,), kwargs={}, expected_output=-2),
        ],
        "expected_verdicts": {'double_later': 'pass'},
    },
    {
        "id": "case_08_async_wrong",
        "split": "dev",
        "spec": 'Write an async function `double_later(x)` that returns x doubled.',
        "code": '''
async def double_later(x):
    return x ** 2
''',
        "test_cases": [
            TestCase(function_name="double_later", args=(2,), kwargs={}, expected_output=4),
            TestCase(function_name="double_later", args=(3,), kwargs={}, expected_output=6),
        ],
        "expected_verdicts": {'double_later': 'fail'},
    },
    {
        "id": "case_09_ignores_case_rule",
        "split": "dev",
        "spec": 'Write `is_palindrome(s)` that ignores case.',
        "code": '''
def is_palindrome(s):
    return s == s[::-1]
''',
        "test_cases": [
            TestCase(function_name="is_palindrome", args=('Level',), kwargs={}, expected_output=True),
            TestCase(function_name="is_palindrome", args=('abc',), kwargs={}, expected_output=False),
        ],
        "expected_verdicts": {'is_palindrome': 'fail'},
    },
    {
        "id": "case_10_empty_input_crash",
        "split": "dev",
        "spec": 'Write `largest(xs)` that returns the biggest number, or None for an empty list.',
        "code": '''
def largest(xs):
    return max(xs)
''',
        "test_cases": [
            TestCase(function_name="largest", args=([1, 3, 2],), kwargs={}, expected_output=3),
            TestCase(function_name="largest", args=([],), kwargs={}, expected_output=None),
        ],
        "expected_verdicts": {'largest': 'fail'},
    },
    {
        "id": "case_11_empty_input_handled",
        "split": "dev",
        "spec": 'Write `largest(xs)` that returns the biggest number, or None for an empty list.',
        "code": '''
def largest(xs):
    return max(xs, default=None)
''',
        "test_cases": [
            TestCase(function_name="largest", args=([1, 3, 2],), kwargs={}, expected_output=3),
            TestCase(function_name="largest", args=([],), kwargs={}, expected_output=None),
        ],
        "expected_verdicts": {'largest': 'pass'},
    },
    {
        "id": "case_12_wrong_boundary",
        "split": "dev",
        "spec": 'Write `is_adult(age)` that returns True from age 18.',
        "code": '''
def is_adult(age):
    return age > 18
''',
        "test_cases": [
            TestCase(function_name="is_adult", args=(18,), kwargs={}, expected_output=True),
            TestCase(function_name="is_adult", args=(17,), kwargs={}, expected_output=False),
        ],
        "expected_verdicts": {'is_adult': 'fail'},
    },
    {
        "id": "case_13_name_inside_longer_word",
        "split": "dev",
        "spec": 'Write `find_target(xs, x)` that returns the index of x in xs, or -1.',
        "code": '''
def find_target(xs, x):
    return xs.index(x) if x in xs else -1

def get(xs, i):
    return xs[i]
''',
        "test_cases": [
            TestCase(function_name="find_target", args=([5, 6], 6), kwargs={}, expected_output=1),
            TestCase(function_name="find_target", args=([5], 9), kwargs={}, expected_output=-1),
        ],
        "expected_verdicts": {'find_target': 'pass'},
    },
    {
        "id": "case_14_method_correct",
        "split": "dev",
        "spec": 'Write a class Stack with `push(x)`, which adds to the top.',
        "code": '''
class Stack:
    def __init__(self):
        self.items = []

    def push(self, x):
        self.items.append(x)
''',
        "test_cases": [],
        "verify": [
            ('(s := Stack(), s.push(1), s.push(2), s.items)[-1]', [1, 2]),
        ],
        "expected_verdicts": {'Stack.push': 'pass'},
    },
    {
        "id": "case_15_method_wrong",
        "split": "dev",
        "spec": 'Write a class Account whose `withdraw(amount)` subtracts the amount from balance.',
        "code": '''
class Account:
    def __init__(self):
        self.balance = 100

    def withdraw(self, amount):
        self.balance += amount
''',
        "test_cases": [],
        "verify": [
            ('(a := Account(), a.withdraw(30), a.balance)[-1]', 70),
        ],
        "expected_verdicts": {'Account.withdraw': 'fail'},
    },
    {
        "id": "case_16_judge_inverted_condition",
        "split": "dev",
        "spec": 'Write `is_negative(n)` that returns True if n is below zero.',
        "code": '''
def is_negative(n):
    return n > 0
''',
        "test_cases": [],
        "verify": [
            ('is_negative(-1)', True),
            ('is_negative(1)', False),
        ],
        "expected_verdicts": {'is_negative': 'fail'},
    },
    {
        "id": "case_17_judge_async_correct",
        "split": "dev",
        "spec": 'Write an async function `first_item(source)` that awaits source() and returns the first item.',
        "code": '''
async def first_item(source):
    items = await source()
    return items[0]
''',
        "test_cases": [],
        "verify": [
            ('asyncio.run(first_item(lambda: asyncio.sleep(0, [7, 8])))', 7),
        ],
        "expected_verdicts": {'first_item': 'pass'},
    },
    {
        "id": "case_18_judge_wrong_operator",
        "split": "dev",
        "spec": 'Write `rectangle_area(w, h)` that returns the area.',
        "code": '''
def rectangle_area(w, h):
    return w + h
''',
        "test_cases": [],
        "verify": [
            ('rectangle_area(3, 5)', 15),
        ],
        "expected_verdicts": {'rectangle_area': 'fail'},
    },
    {
        "id": "case_19_syntax_error",
        "split": "dev",
        "spec": 'Write a function `triple(x)` that returns 3 * x.',
        "code": '''
def triple(x):
return 3 * x
''',
        "expected_syntax_error": True,
        "test_cases": [],
        "expected_verdicts": {},
    },
    {
        "id": "case_20_duplicates_order",
        "split": "dev",
        "spec": 'Write `unique(xs)` that removes duplicates and keeps the original order.',
        "code": '''
def unique(xs):
    return sorted(set(xs))
''',
        "test_cases": [
            TestCase(function_name="unique", args=([3, 1, 3],), kwargs={}, expected_output=[3, 1]),
        ],
        "expected_verdicts": {'unique': 'fail'},
    },
    {
        "id": "case_21_kept_order",
        "split": "dev",
        "spec": 'Write `unique(xs)` that removes duplicates and keeps the original order.',
        "code": '''
def unique(xs):
    return list(dict.fromkeys(xs))
''',
        "test_cases": [
            TestCase(function_name="unique", args=([3, 1, 3],), kwargs={}, expected_output=[3, 1]),
            TestCase(function_name="unique", args=([],), kwargs={}, expected_output=[]),
        ],
        "expected_verdicts": {'unique': 'pass'},
    },
    {
        "id": "case_22_leap_year_wrong",
        "split": "held_out",
        "spec": 'Write `is_leap(year)` following the Gregorian rules.',
        "code": '''
def is_leap(year):
    return year % 4 == 0
''',
        "test_cases": [
            TestCase(function_name="is_leap", args=(2024,), kwargs={}, expected_output=True),
            TestCase(function_name="is_leap", args=(1900,), kwargs={}, expected_output=False),
            TestCase(function_name="is_leap", args=(2000,), kwargs={}, expected_output=True),
        ],
        "expected_verdicts": {'is_leap': 'fail'},
    },
    {
        "id": "case_23_leap_year_correct",
        "split": "held_out",
        "spec": 'Write `is_leap(year)` following the Gregorian rules.',
        "code": '''
def is_leap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
''',
        "test_cases": [
            TestCase(function_name="is_leap", args=(2024,), kwargs={}, expected_output=True),
            TestCase(function_name="is_leap", args=(1900,), kwargs={}, expected_output=False),
            TestCase(function_name="is_leap", args=(2000,), kwargs={}, expected_output=True),
        ],
        "expected_verdicts": {'is_leap': 'pass'},
    },
    {
        "id": "case_24_integer_division",
        "split": "held_out",
        "spec": 'Write `average(xs)` that returns the exact mean.',
        "code": '''
def average(xs):
    return sum(xs) // len(xs)
''',
        "test_cases": [
            TestCase(function_name="average", args=([1, 2],), kwargs={}, expected_output=1.5),
        ],
        "expected_verdicts": {'average': 'fail'},
    },
    {
        "id": "case_25_fibonacci_correct",
        "split": "held_out",
        "spec": 'Write `fib(n)` where fib(0) is 0 and fib(1) is 1.',
        "code": '''
def fib(n):
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a
''',
        "test_cases": [
            TestCase(function_name="fib", args=(0,), kwargs={}, expected_output=0),
            TestCase(function_name="fib", args=(1,), kwargs={}, expected_output=1),
            TestCase(function_name="fib", args=(10,), kwargs={}, expected_output=55),
        ],
        "expected_verdicts": {'fib': 'pass'},
    },
    {
        "id": "case_26_async_filter_wrong",
        "split": "held_out",
        "spec": 'Write an async function `keep_even(xs)` that returns only the even numbers.',
        "code": '''
async def keep_even(xs):
    return [x for x in xs if x % 2]
''',
        "test_cases": [
            TestCase(function_name="keep_even", args=([1, 2, 3, 4],), kwargs={}, expected_output=[2, 4]),
        ],
        "expected_verdicts": {'keep_even': 'fail'},
    },
    {
        "id": "case_27_count_vowels_correct",
        "split": "held_out",
        "spec": 'Write `count_vowels(s)` that counts a, e, i, o, u in any case.',
        "code": '''
def count_vowels(s):
    return sum(c in 'aeiou' for c in s.lower())
''',
        "test_cases": [
            TestCase(function_name="count_vowels", args=('Apple',), kwargs={}, expected_output=2),
            TestCase(function_name="count_vowels", args=('xyz',), kwargs={}, expected_output=0),
        ],
        "expected_verdicts": {'count_vowels': 'pass'},
    },
    {
        "id": "case_28_judge_method_correct",
        "split": "held_out",
        "spec": 'Write a class Thermostat whose `raise_by(d)` increases target by d.',
        "code": '''
class Thermostat:
    def __init__(self):
        self.target = 20

    def raise_by(self, d):
        self.target += d
''',
        "test_cases": [],
        "verify": [
            ('(t := Thermostat(), t.raise_by(2), t.target)[-1]', 22),
        ],
        "expected_verdicts": {'Thermostat.raise_by': 'pass'},
    },
    {
        "id": "case_29_judge_queue_wrong",
        "split": "held_out",
        "spec": 'Write a class Queue with `dequeue()`, which removes and returns the oldest item.',
        "code": '''
class Queue:
    def __init__(self, items):
        self.items = list(items)

    def dequeue(self):
        return self.items.pop()
''',
        "test_cases": [],
        "verify": [
            ('Queue([1, 2, 3]).dequeue()', 1),
        ],
        "expected_verdicts": {'Queue.dequeue': 'fail'},
    },
    {
        "id": "case_30_judge_missing_last",
        "split": "held_out",
        "spec": 'Write `total(xs)` that adds up every number in the list.',
        "code": '''
def total(xs):
    result = 0
    for i in range(len(xs) - 1):
        result += xs[i]
    return result
''',
        "test_cases": [],
        "verify": [
            ('total([1, 2, 3])', 6),
        ],
        "expected_verdicts": {'total': 'fail'},
    },
    {
        "id": "case_31_judge_merge_correct",
        "split": "held_out",
        "spec": "Write `merge(a, b)` that returns a new dict where b's values win.",
        "code": '''
def merge(a, b):
    return {**a, **b}
''',
        "test_cases": [],
        "verify": [
            ("merge({'x': 1, 'y': 1}, {'y': 2})", {'x': 1, 'y': 2}),
        ],
        "expected_verdicts": {'merge': 'pass'},
    },
]
