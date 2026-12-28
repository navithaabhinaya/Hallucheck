"""
Fabricated API Checker (Stage 2, Part 1 -- extended, bug-fixed)

Checks two things:
1. Import-level: does the imported package actually exist? (stdlib or PyPI)
2. Attribute-level: for a call like `requests.get`, does `get` actually
   exist on the real `requests` module?

Design decisions worth knowing cold for an interview:

- Verdict is a 3-state enum (REAL / FABRICATED / UNVERIFIED), not a boolean.
  Guessing wrong when we genuinely don't know (package not installed,
  network down, rate-limited) is worse than admitting uncertainty.

- BUG FIX (found by actually running this, not just reading it): the PyPI
  check originally treated ANY non-200 response as "package doesn't exist".
  That's wrong -- a 403 (rate limit / blocked network), 500, or other
  transient failure is not proof the package is fake. Only a genuine 404
  means "PyPI confirms this name doesn't exist." Everything else (timeouts,
  403s, 5xx, connection errors) now correctly falls back to UNVERIFIED.

- BUG FIX: attribute resolution now walks MULTI-level attribute chains
  (e.g. `os.path.join`), not just one level. The original version split on
  the first dot only, so `os.path.join` became module="os", attr="path.join",
  which isn't resolvable in one hasattr() call. Fixed by walking each
  dotted segment via getattr() in sequence.

- If an import is already FABRICATED, we don't separately flag every call
  on it -- avoids double-counting one root cause as many separate errors.

- A call is only checked if the analyzer traced its root name to an import
  that nothing shadows. A parameter called `string` or `config` is a variable,
  even though modules with those names exist.

- Only the standard library and installed packages are introspected. Anything
  else importable from here (such as HalluCheck's own config.py) is not what
  the submitted code would import.

- KNOWN LIMITATIONS (by design, not oversight): this is AST-based and does
  not track variable types across statements. `resp = requests.get(...);
  resp.json()` cannot be validated, since knowing `resp`'s type requires
  flow-sensitive type inference or actually executing the code. Attributes
  are checked against the versions and platform HalluCheck runs on, so an API
  that exists only elsewhere (such as `os.startfile` on Windows) looks missing.
"""

import importlib
import importlib.metadata
import sys
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from types import ModuleType
from typing import List
import requests

from config import PYPI_LOOKUP_TIMEOUT_SECONDS
from agents.code_analyzer import ImportInfo, CallInfo
from agents.import_names import IMPORT_TO_PYPI


class Verdict(Enum):
    REAL = "real"
    FABRICATED = "fabricated"
    UNVERIFIED = "unverified"


@dataclass
class ImportCheckResult:
    module: str
    verdict: Verdict
    source: str  # "stdlib", "installed", "pypi", "not_found", "relative", "unverified"
    reason: str = ""


@dataclass
class CallCheckResult:
    call_name: str
    verdict: Verdict
    reason: str


# ---------------------------------------------------------------------------
# Import-level checking (package existence)
# ---------------------------------------------------------------------------

def check_stdlib(module_name: str) -> bool:
    return module_name.split(".")[0] in sys.stdlib_module_names


@lru_cache(maxsize=1)
def _installed_packages() -> frozenset:
    return frozenset(importlib.metadata.packages_distributions())


def is_installed(module_name: str) -> bool:
    return module_name.split(".")[0] in _installed_packages()


def check_pypi(module_name: str):
    """
    Returns:
        True  -> confirmed real (200 response)
        False -> confirmed absent (genuine 404)
        None  -> could not determine (timeout, network error, 403, 5xx, etc.)
    """
    top_level = module_name.split(".")[0]
    # The map can go stale, so a mapped name that is gone is not the last word.
    names = dict.fromkeys([IMPORT_TO_PYPI.get(top_level, top_level), top_level])
    for distribution in names:
        try:
            response = requests.get(
                f"https://pypi.org/pypi/{distribution}/json",
                timeout=PYPI_LOOKUP_TIMEOUT_SECONDS,
            )
        except requests.RequestException:
            return None
        if response.status_code == 200:
            return True
        if response.status_code != 404:
            # 403 (rate-limited/blocked), 5xx, etc. -- NOT proof it's fake
            return None
    return False


def check_import(module_name: str) -> ImportCheckResult:
    stdlib = check_stdlib(module_name)
    if stdlib or is_installed(module_name):
        source = "stdlib" if stdlib else "installed"
        if "." in module_name:
            found, reason = resolve_path(module_name)
            if found is False:
                return ImportCheckResult(module_name, Verdict.FABRICATED, "not_found", reason)
            if found is None:
                return ImportCheckResult(module_name, Verdict.UNVERIFIED, "unverified", reason)
        return ImportCheckResult(module_name, Verdict.REAL, source)

    top_level = module_name.split(".")[0]
    pypi_result = check_pypi(module_name)
    if pypi_result is True:
        return ImportCheckResult(module_name, Verdict.REAL, "pypi")
    if pypi_result is None:
        return ImportCheckResult(module_name, Verdict.UNVERIFIED, "unverified",
                                 "PyPI could not be reached or refused the lookup")
    if top_level in IMPORT_TO_PYPI:
        reason = f"PyPI has no package named '{IMPORT_TO_PYPI[top_level]}' or '{top_level}'"
    else:
        reason = (f"Not in the standard library, not installed, and PyPI has no package named "
                  f"'{top_level}' -- likely hallucinated, but it could also be a local module "
                  f"in your project or a package whose PyPI name differs")
    return ImportCheckResult(module_name, Verdict.FABRICATED, "not_found", reason)


# ---------------------------------------------------------------------------
# Attribute-level checking (does the method/attribute actually exist?)
# ---------------------------------------------------------------------------

def resolve_path(path: str):
    """
    Walk a dotted path (e.g. 'os.path.join') from its top-level module, using
    getattr() at each step and importing submodules where needed.

    Returns (True, reason) if it exists, (False, reason) if a step is
    definitely missing, (None, reason) if we could not find out.
    """
    top_level, *segments = path.split(".")
    if not (check_stdlib(top_level) or is_installed(top_level)):
        return None, f"Module '{top_level}' not installed locally -- cannot introspect"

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
    except Exception as e:  # importing or touching a real library can fail in any way
        return None, f"Could not introspect '{path}': {e!r}"

    return True, f"'{path}' resolved successfully"


def check_call(call: CallInfo, fabricated: set) -> CallCheckResult:
    """`fabricated` holds the dotted import paths already reported as fabricated."""
    if not call.targets:
        reason = (
            f"'{call.name.split('.')[0]}' is not an imported module here (a variable, parameter, "
            f"local or built-in name) -- out of scope for this check"
        )
        return CallCheckResult(call.name, Verdict.UNVERIFIED, reason)

    outcomes = []
    for target in call.targets:
        parts = target.split(".")
        prefixes = {".".join(parts[:i]) for i in range(1, len(parts) + 1)}
        if target.startswith("."):
            outcomes.append((None, "Relative import -- the module is not available here"))
        elif prefixes & fabricated:
            root = min(prefixes & fabricated, key=len)
            outcomes.append((None, f"Skipped -- import '{root}' is already reported as fabricated"))
        else:
            outcomes.append(resolve_path(target))

    # With fallback imports, one real target is enough; only call it
    # fabricated if every target is definitely missing.
    for wanted, verdict in ((True, Verdict.REAL), (None, Verdict.UNVERIFIED), (False, Verdict.FABRICATED)):
        for result, reason in outcomes:
            if result is wanted:
                return CallCheckResult(call.name, verdict, reason)


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def check_fabricated_apis(imports: List[ImportInfo], calls: List[CallInfo]):
    import_results = {}

    for imp in imports:
        if imp.level:
            module = "." * imp.level + imp.module
            import_results[module] = ImportCheckResult(
                module, Verdict.UNVERIFIED, "relative", "Relative import -- the module is not available here"
            )
            continue

        if imp.module not in import_results:
            import_results[imp.module] = check_import(imp.module)
        if import_results[imp.module].verdict == Verdict.FABRICATED:
            continue

        for name in imp.names:
            path = f"{imp.module}.{name}"
            if name == "*" or path in import_results:
                continue
            found, reason = resolve_path(path)
            verdict, source = {
                True: (Verdict.REAL, import_results[imp.module].source),
                False: (Verdict.FABRICATED, "not_found"),
                None: (Verdict.UNVERIFIED, "unverified"),
            }[found]
            import_results[path] = ImportCheckResult(path, verdict, source, "" if found else reason)

    fabricated = {r.module for r in import_results.values() if r.verdict == Verdict.FABRICATED}

    # One result per call as written. If the same text means different things
    # in different scopes, keep the most serious verdict.
    severity = {Verdict.REAL: 0, Verdict.UNVERIFIED: 1, Verdict.FABRICATED: 2}
    call_results = {}
    for call in calls:
        result = check_call(call, fabricated)
        previous = call_results.get(call.name)
        if previous is None or severity[result.verdict] > severity[previous.verdict]:
            call_results[call.name] = result

    return list(import_results.values()), list(call_results.values())


if __name__ == "__main__":
    from agents.code_analyzer import analyze_code

    sample_code = '''
import os
import requests
import this_package_definitely_does_not_exist_xyz

def fetch_data(url):
    resp = requests.get(url)
    os.system("echo done")
    os.path.join("a", "b")
    requests.fetch_url(url)  # fabricated method on a real package
    return resp
'''

    analysis = analyze_code(sample_code)
    import_results, call_results = check_fabricated_apis(analysis.imports, analysis.calls)

    print("=== Import checks ===")
    for r in import_results:
        print(f"  [{r.verdict.value.upper()}] {r.module} (source: {r.source})")

    print("\n=== Call checks ===")
    for r in call_results:
        print(f"  [{r.verdict.value.upper()}] {r.call_name} -- {r.reason}")
