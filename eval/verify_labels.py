"""
Checks the golden-set labels against reality, without using the checkers.

    python -m eval.verify_labels

- Fabricated API: looks each "truth" path up in the real library, in plain
  Python, and each expected import by importing it or asking PyPI.
- Spec deviation: runs the code. A "pass" must be right everywhere, a "fail"
  must be wrong somewhere.
- Claims: the evidence for each supported or contradicted claim is a passage of
  the source; unsupported claims have none.
- Citations: asks the DOI system, Crossref and arXiv directly.
- Scope creep: a judgment, so it can only be checked for consistency with the
  labelling rule: everything in_scope is named in the spec, used by the code,
  or listed below; everything scope_creep is not named in the spec.
"""

import ast
import asyncio
import importlib
import re
import sys
import time

import requests

from agents.import_names import IMPORT_TO_PYPI
from eval.golden_set_citations import GOLDEN_SET as CITATIONS
from eval.golden_set_claims import GOLDEN_SET as CLAIMS
from eval.golden_set_fabricated_api import GOLDEN_SET as FABRICATED_API
from eval.golden_set_scope_creep import GOLDEN_SET as SCOPE_CREEP
from eval.golden_set_spec_deviation import GOLDEN_SET as SPEC_DEVIATION

# in_scope without being named in the spec or called by name in the code
IMPLIED_BY_SPEC = {"reverse_words", "Point.__repr__", "timed.wrapper"}


def exists(path: str) -> bool:
    """Import the longest importable prefix, then read the rest as attributes."""
    parts = path.split(".")
    for i in range(len(parts), 0, -1):
        try:
            value = importlib.import_module(".".join(parts[:i]))
        except ModuleNotFoundError:
            continue
        try:
            for attr in parts[i:]:
                value = getattr(value, attr)
            return True
        except AttributeError:
            return False
    return False


def on_pypi(module: str) -> bool:
    name = IMPORT_TO_PYPI.get(module, module)
    status = requests.get(f"https://pypi.org/pypi/{name}/json", timeout=20).status_code
    if status not in (200, 404):
        raise RuntimeError(f"PyPI answered {status} for {name}; cannot verify")
    return status == 200


def parses(code: str) -> bool:
    try:
        ast.parse(code)
        return True
    except SyntaxError:
        return False


def check_fabricated_api(case):
    truth = case.get("truth", {})
    for call, label in case["expected_calls"].items():
        if label == "unverified":
            if call in truth:
                yield f"{call}: unverified, but has a truth path"
        elif exists(truth.get(call, call)) != (label == "real"):
            yield f"{call}: labelled {label}, library disagrees"
    for path, label in case.get("expected_imports", {}).items():
        if label == "unverified":
            continue
        real = exists(path) or ("." not in path and on_pypi(path))
        if real != (label == "real"):
            yield f"import {path}: labelled {label}, reality disagrees"


def check_spec_deviation(case):
    for name, label in case["expected_verdicts"].items():
        namespace = {"asyncio": asyncio}
        exec(case["code"], namespace)
        outcomes = []
        for test in case["test_cases"]:
            try:
                value = namespace[test.function_name](*test.args, **test.kwargs)
                value = asyncio.run(value) if asyncio.iscoroutine(value) else value
                outcomes.append(value == test.expected_output)
            except Exception:
                outcomes.append(False)
        for expression, expected in case.get("verify", []):
            outcomes.append(eval(expression, namespace) == expected)
        if not outcomes:
            # The one original case without evidence of its own.
            outcomes = [namespace["reverse_string"]("abc") == "cba"]
        if all(outcomes) != (label == "pass"):
            yield f"{name}: labelled {label}, outcomes {outcomes}"


def check_scope_creep(case):
    tree = ast.parse(case["code"])
    used = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    defined = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    labelled = {name.split(".")[-1] for name in case["expected_verdicts"]}
    if defined != labelled:
        yield f"functions {defined} but labels {labelled}"
    for name, label in case["expected_verdicts"].items():
        bare = name.split(".")[-1]
        named = re.search(rf"(?<!\w){re.escape(bare)}(?!\w)", case["spec"]) is not None
        if label == "scope_creep" and named:
            yield f"{name}: scope_creep, but the spec names it"
        if label == "in_scope" and not (named or bare in used or bare == "__init__" or name in IMPLIED_BY_SPEC):
            yield f"{name}: in_scope, but neither named nor used"


def check_claims(case):
    for text, label, evidence in case["claims"]:
        if (label == "unsupported") != (evidence == ""):
            yield f"{text!r}: only unsupported claims have no evidence"
        elif evidence not in case["source"]:
            yield f"{text!r}: its evidence is not in the source"


def _fetch(url, **params):
    for delay in (2, 5, 10, None):
        response = requests.get(url, params=params, timeout=20)
        if response.status_code in (200, 404):
            return response if response.status_code == 200 else None
        if delay is None:
            raise RuntimeError(f"{url} answered {response.status_code}; cannot verify")
        time.sleep(delay)


def check_citation(case):
    text, label = case["text"], case["expected"]
    doi = re.search(r"10\.\d{4,}/\S+", text)
    arxiv = re.search(r"arXiv:(\S+)", text)
    if doi:
        found = _fetch(f"https://api.crossref.org/works/{doi.group()}")
        if found:
            entry = found.json()["message"]
            title, authors = entry["title"][0], [a.get("family", "") for a in entry["author"]]
            years = {str(entry[k]["date-parts"][0][0]) for k in ("issued", "published-print") if k in entry}
        elif _fetch(f"https://doi.org/api/handles/{doi.group()}"):
            yield "the DOI exists outside Crossref"
            return
    elif arxiv:
        found = _fetch(f"https://arxiv.org/abs/{arxiv.group(1)}")
        if found:
            title = re.search(r'citation_title" content="([^"]+)', found.text).group(1)
            authors = [a.split(",")[0] for a in re.findall(r'citation_author" content="([^"]+)', found.text)]
            years = {re.search(r'citation_date" content="(\d{4})', found.text).group(1)}
    else:
        return  # URLs and title-only references: the label follows from how the case was made
    if (found is None) != (label == "not_found"):
        yield f"labelled {label}, but the index {'has' if found else 'does not have'} it"
    elif found:
        cited = re.match(r"([^(]+)\((\d{4})\)", text)
        surnames = re.findall(r"([A-Z][a-z]\w+|LeCun),", cited.group(1))
        exact = title.lower() in text.lower() and cited.group(2) in years and set(surnames) <= set(authors)
        if exact != (label == "verified"):
            yield f"labelled {label}, but the published details are {title!r}, {years}, {authors[:4]}"


def main() -> int:
    problems = 0
    for title, golden_set, check in (
        ("Fabricated API", FABRICATED_API, check_fabricated_api),
        ("Scope creep", SCOPE_CREEP, check_scope_creep),
        ("Spec deviation", SPEC_DEVIATION, check_spec_deviation),
        ("Claims", CLAIMS, check_claims),
        ("Citations", CITATIONS, check_citation),
    ):
        found = []
        for case in golden_set:
            broken = case.get("expected_syntax_error", False)
            if "code" in case and parses(case["code"]) == broken:
                found.append(f"[{case['id']}] syntax label is wrong")
            elif not broken:
                found += [f"[{case['id']}] {p}" for p in check(case)]
        held_out = sum(c["split"] == "held_out" for c in golden_set)
        print(f"{title}: {len(golden_set)} cases ({held_out} held out), {len(found)} label problem(s)")
        for problem in found:
            print(f"  {problem}")
        problems += len(found)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
