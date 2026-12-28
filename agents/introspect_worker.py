"""
Looks dotted paths up in real libraries. Run as a separate process, because
importing a library runs its code: it can hang, crash, print or open windows.

Reads a JSON list of paths on stdin. Writes one JSON line per path, so answers
found before a hang are not lost: [path, true | false | null, reason]
"""

import importlib
import json
import os
import sys
import warnings
from types import ModuleType


def resolve(path: str):
    """(True, reason) if it exists, (False, reason) if a step is definitely
    missing, (None, reason) if we could not find out."""
    top_level, *segments = path.split(".")
    resolved = top_level
    try:
        current = importlib.import_module(top_level)
        for segment in segments:
            if hasattr(current, segment):
                current = getattr(current, segment)
            elif isinstance(current, ModuleType):
                try:
                    current = importlib.import_module(f"{resolved}.{segment}")
                except ModuleNotFoundError as e:
                    if e.name != f"{resolved}.{segment}":
                        raise  # the submodule exists but needs something else
                    return False, f"'{segment}' not found on '{resolved}' -- likely hallucinated"
            else:
                return False, f"'{segment}' not found on '{resolved}' -- likely hallucinated"
            resolved += f".{segment}"
    except BaseException as e:  # a real library can fail in any way, even SystemExit
        return None, f"Could not introspect '{path}': {repr(e)[:200]}"
    return True, f"'{path}' resolved successfully"


if __name__ == "__main__":
    warnings.simplefilter("ignore")
    results = os.fdopen(os.dup(1), "w")
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)  # libraries may print on import
    for path in json.load(sys.stdin):
        print(json.dumps([path, *resolve(path)]), file=results, flush=True)
    os._exit(0)
