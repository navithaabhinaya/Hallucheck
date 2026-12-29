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
  the submitted code would import. Importing a library runs its code, so this
  happens in a separate process with a timeout (introspect_worker.py), and
  nothing is ever installed in order to check it.

- KNOWN LIMITATIONS (by design, not oversight): this is AST-based and does
  not track variable types across statements. `resp = requests.get(...);
  resp.json()` cannot be validated, since knowing `resp`'s type requires
  flow-sensitive type inference or actually executing the code. Attributes
  are checked against the versions and platform HalluCheck runs on, so an API
  that exists only elsewhere (such as `os.startfile` on Windows) looks missing.
"""

import importlib.metadata
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List
import requests

from config import INTROSPECTION_TIMEOUT_SECONDS, LOOKUP_CACHE_DAYS, PYPI_LOOKUP_TIMEOUT_SECONDS
from agents.code_analyzer import ImportInfo, CallInfo
from agents.import_names import IMPORT_TO_PYPI
from services import store
from services.runtime import current_run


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
    line: int = 0


@dataclass
class CallCheckResult:
    call_name: str
    verdict: Verdict
    reason: str
    line: int = 0
    # True for variables, local functions and built-ins: not a claim about a
    # library, so there is nothing for this check to verify.
    out_of_scope: bool = False


# ---------------------------------------------------------------------------
# Import-level checking (package existence)
# ---------------------------------------------------------------------------

def check_stdlib(module_name: str) -> bool:
    return module_name.split(".")[0] in sys.stdlib_module_names


@lru_cache(maxsize=1)
def _installed_packages() -> frozenset:
    # Not HalluCheck's own modules: `import config` in submitted code is not ours.
    return frozenset(
        name for name, distributions in importlib.metadata.packages_distributions().items()
        if set(distributions) != {"hallucheck"}
    )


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
    run = current_run()
    use_cache = run is None or run.use_cache
    if use_cache and (cached := store.cache_get("pypi", top_level, LOOKUP_CACHE_DAYS)) is not None:
        return cached
    for distribution in names:
        try:
            response = requests.get(
                f"https://pypi.org/pypi/{distribution}/json",
                timeout=PYPI_LOOKUP_TIMEOUT_SECONDS,
            )
        except requests.RequestException:
            return None
        if response.status_code == 200:
            if use_cache:
                store.cache_put("pypi", top_level, True)
            return True
        if response.status_code != 404:
            # 403 (rate-limited/blocked), 5xx, etc. -- NOT proof it's fake
            return None
    if use_cache:
        store.cache_put("pypi", top_level, False)
    return False


def check_import(module_name: str, resolved: dict) -> ImportCheckResult:
    """`resolved` holds resolve_paths() answers, needed for submodules."""
    stdlib = check_stdlib(module_name)
    if stdlib or is_installed(module_name):
        source = "stdlib" if stdlib else "installed"
        if "." in module_name:
            found, reason = resolved[module_name]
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

def resolve_paths(paths: Iterable[str]) -> Dict[str, tuple]:
    """
    Look dotted paths (e.g. 'os.path.join') up in the real libraries.

    Maps each path to (True, reason) if it exists, (False, reason) if a step
    is definitely missing, or (None, reason) if we could not find out.
    """
    answers, wanted = {}, []
    for path in dict.fromkeys(paths):
        top_level = path.split(".")[0]
        if check_stdlib(top_level) or is_installed(top_level):
            wanted.append(path)
        else:
            answers[path] = (None, f"Module '{top_level}' not installed locally -- cannot introspect")
    if not wanted:
        return answers

    worker = [sys.executable, "-I", str(Path(__file__).with_name("introspect_worker.py"))]
    with tempfile.TemporaryDirectory() as empty_dir:
        # No secrets in the environment, and nothing that can open a browser.
        env = {"PATH": os.environ.get("PATH", ""), "HOME": empty_dir, "BROWSER": "true"}
        try:
            output = subprocess.run(worker, input=json.dumps(wanted), capture_output=True, text=True,
                                    timeout=INTROSPECTION_TIMEOUT_SECONDS, cwd=empty_dir, env=env).stdout
        except subprocess.TimeoutExpired as e:
            output = (e.stdout or b"").decode()
    for line in output.splitlines():
        try:
            path, found, reason = json.loads(line)
        except ValueError:
            continue  # cut off by the timeout
        answers[path] = (found, reason)
    for path in wanted:
        answers.setdefault(path, (None, f"Could not introspect '{path}': the library hung or crashed on import"))
    return answers


def check_call(call: CallInfo, fabricated: set, resolved: dict) -> CallCheckResult:
    """`fabricated` holds the dotted import paths already reported as fabricated."""
    if not call.targets:
        reason = (
            f"'{call.name.split('.')[0]}' is not an imported module here (a variable, parameter, "
            f"local or built-in name) -- out of scope for this check"
        )
        return CallCheckResult(call.name, Verdict.UNVERIFIED, reason, call.line_number, out_of_scope=True)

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
            outcomes.append(resolved[target])

    # With fallback imports, one real target is enough; only call it
    # fabricated if every target is definitely missing.
    for wanted, verdict in ((True, Verdict.REAL), (None, Verdict.UNVERIFIED), (False, Verdict.FABRICATED)):
        for result, reason in outcomes:
            if result is wanted:
                return CallCheckResult(call.name, verdict, reason, call.line_number)


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def check_fabricated_apis(imports: List[ImportInfo], calls: List[CallInfo]):
    # Everything is looked up in one go, so libraries are imported only once.
    paths = [imp.module for imp in imports if not imp.level and "." in imp.module]
    paths += [f"{imp.module}.{n}" for imp in imports if not imp.level for n in imp.names if n != "*"]
    paths += [t for call in calls for t in call.targets if not t.startswith(".")]
    resolved = resolve_paths(paths)
    import_results = {}

    for imp in imports:
        if imp.level:
            module = "." * imp.level + imp.module
            import_results[module] = ImportCheckResult(
                module, Verdict.UNVERIFIED, "relative", "Relative import -- the module is not available here", imp.line_number
            )
            continue

        if imp.module not in import_results:
            import_results[imp.module] = check_import(imp.module, resolved)
            import_results[imp.module].line = imp.line_number
        if import_results[imp.module].verdict == Verdict.FABRICATED:
            continue

        for name in imp.names:
            path = f"{imp.module}.{name}"
            if name == "*" or path in import_results:
                continue
            found, reason = resolved[path]
            verdict, source = {
                True: (Verdict.REAL, import_results[imp.module].source),
                False: (Verdict.FABRICATED, "not_found"),
                None: (Verdict.UNVERIFIED, "unverified"),
            }[found]
            import_results[path] = ImportCheckResult(path, verdict, source, "" if found else reason, imp.line_number)

    fabricated = {r.module for r in import_results.values() if r.verdict == Verdict.FABRICATED}

    # One result per call as written. If the same text means different things
    # in different scopes, keep the most serious verdict.
    severity = {Verdict.REAL: 0, Verdict.UNVERIFIED: 1, Verdict.FABRICATED: 2}
    call_results = {}
    for call in calls:
        result = check_call(call, fabricated, resolved)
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
