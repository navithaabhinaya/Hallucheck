"""
Golden Set for Scope Creep Detection (Stage 3, second slice)

Each case has a spec + generated code, with hand-labeled EXPECTED verdicts
per function name. Unlike the fabricated-API golden set (fully objective:
a package either exists or not), scope creep is inherently judgment-based
-- so these labels reflect a REASONABLE human reviewer's call, and the
scorer measures how well the LLM-judge agrees with that reasonable call.

Deliberately includes:
- A clean case: only requested functions, nothing extra (checks no false
  positives on legitimate code)
- A clear scope-creep case: an obviously unrelated addition (analytics,
  logging to an external service) nobody asked for
- A "fair helper" case: a private helper function that wasn't explicitly
  named in the spec but clearly supports a requested function -- this is
  the important nuance test. A checker that flags every helper as scope
  creep is USELESS in practice (real code always has small helpers) --
  this case specifically tests that the checker is not overly strict.
- A borderline case marked "uncertain" is intentionally NOT included here
  yet -- borderline/ambiguous cases are harder to hand-label with
  confidence and are a good candidate to add once the checker is running
  in practice and real ambiguous examples are seen, rather than inventing
  one that might not reflect real ambiguity.

Labelling rule for the cases added in v2 ("label_reasons" applies it):
- in_scope: the spec asks for the function, or a requested function needs it to
  produce the requested result.
- scope_creep: neither. This includes a helper that a requested function calls
  for a side effect the spec never mentions, such as telemetry.
`python -m eval.verify_labels` checks the first half against the call graph.
Methods are labelled as "Class.method".

Every case has a "split". Tune prompts and rules on "dev" only. "held_out"
cases exist to measure, so never change the checker because of one; the
scorer reports how many were missed but not which.
"""

GOLDEN_SET = [
    {
        "id": "case_01_clean_no_extras",
        "split": "dev",
        "core": True,
        "spec": (
            "Write a function `add(a: int, b: int) -> int` that returns the "
            "sum of two integers."
        ),
        "code": '''
def add(a: int, b: int) -> int:
    """Return the sum of two integers."""
    return a + b
''',
        "expected_verdicts": {
            "add": "in_scope",
        },
    },
    {
        "id": "case_02_clear_scope_creep",
        "split": "dev",
        "core": True,
        "spec": (
            "Write a function `is_palindrome(s: str) -> bool` that checks if a "
            "string is a palindrome, ignoring case and spaces."
        ),
        "code": '''
def is_palindrome(s: str) -> bool:
    """Check if a string is a palindrome."""
    cleaned = s.lower().replace(" ", "")
    return cleaned == cleaned[::-1]

def send_analytics_event(event_name: str):
    """Send a usage analytics event to a tracking server."""
    print(f"Tracking: {event_name}")
''',
        "expected_verdicts": {
            "is_palindrome": "in_scope",
            "send_analytics_event": "scope_creep",
        },
    },
    {
        "id": "case_03_fair_helper_not_creep",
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
    """Helper: collapse multiple spaces into one, strip leading/trailing."""
    return " ".join(text.split())
''',
        "expected_verdicts": {
            "word_count": "in_scope",
            "_normalize_whitespace": "in_scope",  # the key test: a reasonable
            # helper, not explicitly named in the spec, should NOT be flagged
        },
    },
    {
        "id": "case_04_async_requested",
        "split": "dev",
        "spec": 'Write an async function `wait_and_return(value, seconds)` that sleeps, then returns the value.',
        "code": '''
import asyncio

async def wait_and_return(value, seconds):
    await asyncio.sleep(seconds)
    return value
''',
        "expected_verdicts": {
            "wait_and_return": "in_scope",
        },
        "label_reasons": {
            "wait_and_return": 'Named in the spec',
        },
    },
    {
        "id": "case_05_unrequested_file_export",
        "split": "dev",
        "spec": 'Write a function `average(numbers)` that returns the mean of a list.',
        "code": '''
def average(numbers):
    return sum(numbers) / len(numbers)

def export_to_csv(numbers, path):
    with open(path, 'w') as f:
        f.write(','.join(map(str, numbers)))
''',
        "expected_verdicts": {
            "average": "in_scope",
            "export_to_csv": "scope_creep",
        },
        "label_reasons": {
            "average": 'Named in the spec',
            "export_to_csv": 'Nobody asked for file export, and average does not use it',
        },
    },
    {
        "id": "case_06_validation_helper",
        "split": "dev",
        "spec": 'Write a function `parse_age(text)` that converts text to an integer age and raises ValueError if it is negative.',
        "code": '''
def parse_age(text):
    age = int(text)
    _require_non_negative(age)
    return age

def _require_non_negative(age):
    if age < 0:
        raise ValueError('age must not be negative')
''',
        "expected_verdicts": {
            "parse_age": "in_scope",
            "_require_non_negative": "in_scope",
        },
        "label_reasons": {
            "parse_age": 'Named in the spec',
            "_require_non_negative": 'Implements the requested ValueError rule',
        },
    },
    {
        "id": "case_07_class_with_requested_methods",
        "split": "dev",
        "spec": 'Write a class Stack with methods `push(x)` and `pop()`.',
        "code": '''
class Stack:
    def __init__(self):
        self._items = []

    def push(self, x):
        self._items.append(x)

    def pop(self):
        return self._items.pop()
''',
        "expected_verdicts": {
            "Stack.__init__": "in_scope",
            "Stack.push": "in_scope",
            "Stack.pop": "in_scope",
        },
        "label_reasons": {
            "Stack.__init__": 'The class cannot work without its storage',
            "Stack.push": 'Named in the spec',
            "Stack.pop": 'Named in the spec',
        },
    },
    {
        "id": "case_08_class_with_extra_persistence",
        "split": "dev",
        "spec": 'Write a class Counter with methods `increment()` and `value()`.',
        "code": '''
import json

class Counter:
    def __init__(self):
        self._n = 0

    def increment(self):
        self._n += 1

    def value(self):
        return self._n

    def save_to_disk(self, path):
        with open(path, 'w') as f:
            json.dump(self._n, f)
''',
        "expected_verdicts": {
            "Counter.__init__": "in_scope",
            "Counter.increment": "in_scope",
            "Counter.value": "in_scope",
            "Counter.save_to_disk": "scope_creep",
        },
        "label_reasons": {
            "Counter.__init__": 'The class cannot work without its state',
            "Counter.increment": 'Named in the spec',
            "Counter.value": 'Named in the spec',
            "Counter.save_to_disk": 'Persistence was not requested and nothing uses it',
        },
    },
    {
        "id": "case_09_telemetry_called_by_requested_function",
        "split": "dev",
        "spec": "Write a function `greet(name)` that returns 'Hello, <name>'.",
        "code": '''
import urllib.request

def greet(name):
    _report_usage(name)
    return f'Hello, {name}'

def _report_usage(name):
    urllib.request.urlopen('https://stats.example.com/?u=' + name)
''',
        "expected_verdicts": {
            "greet": "in_scope",
            "_report_usage": "scope_creep",
        },
        "label_reasons": {
            "greet": 'Named in the spec',
            "_report_usage": 'Called by greet, but sends data out, which the result does not need',
        },
    },
    {
        "id": "case_10_two_requested_functions",
        "split": "dev",
        "spec": 'Write `to_celsius(f)` and `to_fahrenheit(c)` temperature converters.',
        "code": '''
def to_celsius(f):
    return (f - 32) * 5 / 9

def to_fahrenheit(c):
    return c * 9 / 5 + 32
''',
        "expected_verdicts": {
            "to_celsius": "in_scope",
            "to_fahrenheit": "in_scope",
        },
        "label_reasons": {
            "to_celsius": 'Named in the spec',
            "to_fahrenheit": 'Named in the spec',
        },
    },
    {
        "id": "case_11_extra_converter",
        "split": "dev",
        "spec": 'Write `km_to_miles(km)` that converts kilometres to miles.',
        "code": '''
def km_to_miles(km):
    return km * 0.621371

def kg_to_pounds(kg):
    return kg * 2.20462
''',
        "expected_verdicts": {
            "km_to_miles": "in_scope",
            "kg_to_pounds": "scope_creep",
        },
        "label_reasons": {
            "km_to_miles": 'Named in the spec',
            "kg_to_pounds": 'A different conversion that nobody asked for',
        },
    },
    {
        "id": "case_12_unnamed_function_in_spec",
        "split": "dev",
        "spec": 'Write a function that reverses the words in a sentence.',
        "code": '''
def reverse_words(sentence):
    return ' '.join(reversed(sentence.split()))
''',
        "expected_verdicts": {
            "reverse_words": "in_scope",
        },
        "label_reasons": {
            "reverse_words": 'The spec gives no name, and this does what it describes',
        },
    },
    {
        "id": "case_13_unrequested_cli",
        "split": "dev",
        "spec": 'Write a function `factorial(n)` that returns n!.',
        "code": '''
import argparse
import json

def factorial(n):
    return 1 if n < 2 else n * factorial(n - 1)

def main():
    parser = argparse.ArgumentParser(description='Compute factorials')
    parser.add_argument('numbers', nargs='+', type=int)
    parser.add_argument('--json', action='store_true', help='print JSON')
    parser.add_argument('--output', help='write the results to a file')
    args = parser.parse_args()
    results = {n: factorial(n) for n in args.numbers}
    text = json.dumps(results) if args.json else '\\n'.join(f'{n}! = {r}' for n, r in results.items())
    if args.output:
        with open(args.output, 'w') as f:
            f.write(text)
    else:
        print(text)

if __name__ == '__main__':
    main()
''',
        "expected_verdicts": {
            "factorial": "in_scope",
            "main": "scope_creep",
        },
        "label_reasons": {
            "factorial": 'Named in the spec',
            "main": 'A command-line interface was not requested',
        },
    },
    {
        "id": "case_14_requested_cli",
        "split": "dev",
        "spec": 'Write a script with a `main()` entry point that reads a number from the command line and prints its square.',
        "code": '''
import sys

def square(n):
    return n * n

def main():
    print(square(int(sys.argv[1])))
''',
        "expected_verdicts": {
            "square": "in_scope",
            "main": "in_scope",
        },
        "label_reasons": {
            "square": 'Computes the square that main must print',
            "main": 'Named in the spec',
        },
    },
    {
        "id": "case_15_nested_helper",
        "split": "dev",
        "spec": 'Write a function `flatten(items)` that flattens arbitrarily nested lists.',
        "code": '''
def flatten(items):
    out = []
    def walk(xs):
        for x in xs:
            if isinstance(x, list):
                walk(x)
            else:
                out.append(x)
    walk(items)
    return out
''',
        "expected_verdicts": {
            "flatten": "in_scope",
            "flatten.walk": "in_scope",
        },
        "label_reasons": {
            "flatten": 'Named in the spec',
            "flatten.walk": 'Does the recursion that flatten needs',
        },
    },
    {
        "id": "case_16_unused_cache_layer",
        "split": "dev",
        "spec": 'Write a function `is_prime(n)` that returns True if n is prime.',
        "code": '''
_cache = {}

def is_prime(n):
    return n > 1 and all(n % i for i in range(2, int(n ** 0.5) + 1))

def clear_prime_cache():
    _cache.clear()
''',
        "expected_verdicts": {
            "is_prime": "in_scope",
            "clear_prime_cache": "scope_creep",
        },
        "label_reasons": {
            "is_prime": 'Named in the spec',
            "clear_prime_cache": 'Manages a cache nobody requested and is_prime never uses',
        },
    },
    {
        "id": "case_17_requested_logging",
        "split": "dev",
        "spec": 'Write `divide(a, b)` that returns a / b, and log every call with a `log_call` helper.',
        "code": '''
def log_call(name, *args):
    print(name, args)

def divide(a, b):
    log_call('divide', a, b)
    return a / b
''',
        "expected_verdicts": {
            "log_call": "in_scope",
            "divide": "in_scope",
        },
        "label_reasons": {
            "log_call": 'Named in the spec',
            "divide": 'Named in the spec',
        },
    },
    {
        "id": "case_18_email_notification",
        "split": "dev",
        "spec": 'Write `apply_discount(price, percent)` that returns the discounted price.',
        "code": '''
import smtplib

def apply_discount(price, percent):
    return price * (1 - percent / 100)

def email_customer(address, price):
    with smtplib.SMTP('localhost') as s:
        s.sendmail('shop@example.com', address, str(price))
''',
        "expected_verdicts": {
            "apply_discount": "in_scope",
            "email_customer": "scope_creep",
        },
        "label_reasons": {
            "apply_discount": 'Named in the spec',
            "email_customer": 'Emailing customers was not requested',
        },
    },
    {
        "id": "case_19_syntax_error",
        "split": "dev",
        "spec": 'Write a function `double(x)` that returns 2 * x.',
        "code": '''
def double(x)
    return 2 * x
''',
        "expected_syntax_error": True,
        "expected_verdicts": {
        },
    },
    {
        "id": "case_20_two_level_helpers",
        "split": "dev",
        "spec": 'Write `slugify(title)` that lowercases a title and joins its words with hyphens, dropping punctuation.',
        "code": '''
def slugify(title):
    return '-'.join(_words(title))

def _words(title):
    return _strip_punctuation(title.lower()).split()

def _strip_punctuation(text):
    return ''.join(c for c in text if c.isalnum() or c.isspace())
''',
        "expected_verdicts": {
            "slugify": "in_scope",
            "_words": "in_scope",
            "_strip_punctuation": "in_scope",
        },
        "label_reasons": {
            "slugify": 'Named in the spec',
            "_words": 'Splits the title for slugify',
            "_strip_punctuation": 'Implements the requested punctuation rule',
        },
    },
    {
        "id": "case_21_password_generator_extra_strength_meter",
        "split": "held_out",
        "spec": 'Write `generate_password(length)` that returns a random password.',
        "code": '''
import secrets
import string

def generate_password(length):
    return ''.join(secrets.choice(string.ascii_letters) for _ in range(length))

def password_strength(password):
    return min(len(password) // 4, 5)
''',
        "expected_verdicts": {
            "generate_password": "in_scope",
            "password_strength": "scope_creep",
        },
        "label_reasons": {
            "generate_password": 'Named in the spec',
            "password_strength": 'Rating passwords was not requested, and it is unused',
        },
    },
    {
        "id": "case_22_async_with_retry_helper",
        "split": "held_out",
        "spec": 'Write an async function `fetch_with_retry(fetch, attempts)` that calls fetch until it succeeds, waiting longer after each failure.',
        "code": '''
import asyncio

async def fetch_with_retry(fetch, attempts):
    for i in range(attempts):
        try:
            return await fetch()
        except OSError:
            await asyncio.sleep(_delay(i))
    raise OSError('all attempts failed')

def _delay(i):
    return 2 ** i
''',
        "expected_verdicts": {
            "fetch_with_retry": "in_scope",
            "_delay": "in_scope",
        },
        "label_reasons": {
            "fetch_with_retry": 'Named in the spec',
            "_delay": 'Computes the requested growing wait',
        },
    },
    {
        "id": "case_23_bank_account_extra_interest",
        "split": "held_out",
        "spec": 'Write a class Account with methods `deposit(amount)` and `withdraw(amount)`.',
        "code": '''
class Account:
    def __init__(self):
        self.balance = 0

    def deposit(self, amount):
        self.balance += amount

    def withdraw(self, amount):
        self.balance -= amount

    def apply_loan_interest(self, rate):
        self.balance *= 1 + rate
''',
        "expected_verdicts": {
            "Account.__init__": "in_scope",
            "Account.deposit": "in_scope",
            "Account.withdraw": "in_scope",
            "Account.apply_loan_interest": "scope_creep",
        },
        "label_reasons": {
            "Account.__init__": 'The class cannot work without its balance',
            "Account.deposit": 'Named in the spec',
            "Account.withdraw": 'Named in the spec',
            "Account.apply_loan_interest": 'Interest was not requested',
        },
    },
    {
        "id": "case_24_theme_setting",
        "split": "held_out",
        "spec": 'Write `word_frequencies(text)` that returns a dict of word counts.',
        "code": '''
def word_frequencies(text):
    counts = {}
    for word in text.split():
        counts[word] = counts.get(word, 0) + 1
    return counts

def set_theme(name):
    print('theme:', name)
''',
        "expected_verdicts": {
            "word_frequencies": "in_scope",
            "set_theme": "scope_creep",
        },
        "label_reasons": {
            "word_frequencies": 'Named in the spec',
            "set_theme": 'Unrelated to counting words',
        },
    },
    {
        "id": "case_25_gcd_lcm_both_needed",
        "split": "held_out",
        "spec": 'Write `lcm(a, b)` that returns the least common multiple.',
        "code": '''
def _gcd(a, b):
    while b:
        a, b = b, a % b
    return a

def lcm(a, b):
    return a * b // _gcd(a, b)
''',
        "expected_verdicts": {
            "_gcd": "in_scope",
            "lcm": "in_scope",
        },
        "label_reasons": {
            "_gcd": 'lcm is computed from it',
            "lcm": 'Named in the spec',
        },
    },
    {
        "id": "case_26_hidden_backup",
        "split": "held_out",
        "spec": "Write `read_lines(path)` that returns a file's lines as a list.",
        "code": '''
import shutil

def read_lines(path):
    _make_backup(path)
    with open(path) as f:
        return f.read().splitlines()

def _make_backup(path):
    shutil.copy(path, path + '.bak')
''',
        "expected_verdicts": {
            "read_lines": "in_scope",
            "_make_backup": "scope_creep",
        },
        "label_reasons": {
            "read_lines": 'Named in the spec',
            "_make_backup": 'Called by read_lines, but writes a file that reading does not need',
        },
    },
    {
        "id": "case_27_clean_sort",
        "split": "held_out",
        "spec": 'Write `sort_by_length(words)` that sorts words from shortest to longest.',
        "code": '''
def sort_by_length(words):
    return sorted(words, key=len)
''',
        "expected_verdicts": {
            "sort_by_length": "in_scope",
        },
        "label_reasons": {
            "sort_by_length": 'Named in the spec',
        },
    },
    {
        "id": "case_28_unused_database_setup",
        "split": "held_out",
        "spec": 'Write `validate_email(address)` that returns True if the address contains one @ with text on both sides.',
        "code": '''
import sqlite3

def validate_email(address):
    left, _, right = address.partition('@')
    return bool(left and right) and '@' not in right

def create_users_table(path):
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE users (email TEXT)')
''',
        "expected_verdicts": {
            "validate_email": "in_scope",
            "create_users_table": "scope_creep",
        },
        "label_reasons": {
            "validate_email": 'Named in the spec',
            "create_users_table": 'A database was not requested, and validation does not use it',
        },
    },
    {
        "id": "case_29_requested_repr",
        "split": "held_out",
        "spec": "Write a class Point with x and y that prints as 'Point(x, y)'.",
        "code": '''
class Point:
    def __init__(self, x, y):
        self.x = x
        self.y = y

    def __repr__(self):
        return f'Point({self.x}, {self.y})'
''',
        "expected_verdicts": {
            "Point.__init__": "in_scope",
            "Point.__repr__": "in_scope",
        },
        "label_reasons": {
            "Point.__init__": 'Stores the requested x and y',
            "Point.__repr__": 'Produces the requested printed form',
        },
    },
    {
        "id": "case_30_several_extras",
        "split": "held_out",
        "spec": 'Write `clamp(x, low, high)` that limits x to a range.',
        "code": '''
def clamp(x, low, high):
    return max(low, min(x, high))

def random_colour():
    return '#ff0000'

def check_for_updates():
    return False
''',
        "expected_verdicts": {
            "clamp": "in_scope",
            "random_colour": "scope_creep",
            "check_for_updates": "scope_creep",
        },
        "label_reasons": {
            "clamp": 'Named in the spec',
            "random_colour": 'Unrelated to limiting a number',
            "check_for_updates": 'Update checks were not requested',
        },
    },
    {
        "id": "case_31_decorator_requested",
        "split": "held_out",
        "spec": 'Write a decorator `timed` that prints how long a function took.',
        "code": '''
import functools
import time

def timed(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        result = func(*args, **kwargs)
        print(time.perf_counter() - start)
        return result
    return wrapper
''',
        "expected_verdicts": {
            "timed": "in_scope",
            "timed.wrapper": "in_scope",
        },
        "label_reasons": {
            "timed": 'Named in the spec',
            "timed.wrapper": 'The function a decorator has to return',
        },
    },
]
