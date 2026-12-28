"""
Runs inside the sandbox container: reads one JSON job on stdin, calls the
function with each test case, and writes one JSON result to stdout.

Values travel as Python literals, because JSON has no tuples, sets or
integer dict keys.
"""

import ast
import asyncio
import inspect
import json
import os
import sys


def _same(actual, expected) -> bool:
    """Equal, treating lists and tuples alike: test cases written in JSON
    cannot express a tuple."""
    if isinstance(actual, (list, tuple)) and isinstance(expected, (list, tuple)):
        return len(actual) == len(expected) and all(map(_same, actual, expected))
    return bool(actual == expected)


def execute(job: dict) -> dict:
    """{"failures": [...]}, {"error": ...} if the code is broken, or {"not_run": ...}."""
    name = job["function"]
    namespace = {"__name__": "submitted"}
    try:
        exec(compile(job["code"], "submitted.py", "exec"), namespace)
    except BaseException as e:
        # A package this image lacks says nothing about the code.
        missing = (e.name or "").split(".")[0] if isinstance(e, ModuleNotFoundError) else None
        if missing and missing not in sys.stdlib_module_names:
            return {"not_run": f"the sandbox has no '{missing}' package"}
        return {"error": f"Code failed to load: {e!r}"}

    func = namespace.get(name)
    if not callable(func):
        return {"error": f"Function '{name}' not found or not callable"}

    failures = []
    for case in job["cases"]:
        args, kwargs, expected = (ast.literal_eval(case[k]) for k in ("args", "kwargs", "expected"))
        shown = ", ".join([*map(repr, args), *(f"{k}={v!r}" for k, v in kwargs.items())])
        try:
            actual = func(*args, **kwargs)
            if inspect.iscoroutine(actual):
                actual = asyncio.run(actual)
            if not _same(actual, expected):
                failures.append(f"{name}({shown}) -> expected {expected!r}, got {repr(actual)[:200]}")
        except BaseException as e:
            failures.append(f"{name}({shown}) -> raised {repr(e)[:200]}")
    return {"failures": failures}


if __name__ == "__main__":
    # Keep the real stdout for the result; whatever the code prints is dropped.
    result_stream = os.fdopen(os.dup(1), "w")
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
    os.dup2(1, 2)
    json.dump(execute(json.load(sys.stdin)), result_stream)
    result_stream.flush()
    os._exit(0)  # do not wait for threads the code may have left behind
