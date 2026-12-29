"""
One result format for every checker, so the UI, the API and exports need only
one renderer.

How each checker's own verdict maps to a finding:

| finding     | code checks          | claims       | citations  |
|-------------|----------------------|--------------|------------|
| pass        | real, in_scope, pass | supported    | verified   |
| fail        | fabricated,          | contradicted | mismatch   |
|             | scope_creep, fail    |              |            |
| unsupported |                      | unsupported  | not_found  |
| unverified  | unverified,          | unverified   | unverified |
|             | uncertain            |              |            |

A reference that is not found is "unsupported", not "fail", because a missing
index entry does not prove it is fake. The checker's own word is kept at the
start of `reason`.
"""

from dataclasses import asdict, dataclass
from typing import List, Optional

VERDICTS = {
    "real": "pass", "in_scope": "pass", "pass": "pass", "supported": "pass", "verified": "pass",
    "fabricated": "fail", "scope_creep": "fail", "fail": "fail", "contradicted": "fail", "mismatch": "fail",
    "syntax_error": "fail",
    "unsupported": "unsupported", "not_found": "unsupported",
    "unverified": "unverified", "uncertain": "unverified",
}
ORDER = ("fail", "unsupported", "unverified", "pass")


@dataclass
class Location:
    line: Optional[int] = None    # code or pasted source: line number
    page: Optional[int] = None    # document: page number, if it has pages
    start: Optional[int] = None   # document: character range, on that page
    end: Optional[int] = None


@dataclass
class Finding:
    check: str
    target: str
    verdict: str      # pass | fail | unsupported | unverified
    severity: str     # none | low | medium | high
    reason: str
    evidence: str
    location: Location
    method: str       # deterministic | test_execution | llm_judge


def _finding(check, target, own_verdict, reason, method, evidence="", location=None) -> Finding:
    verdict = VERDICTS[own_verdict]
    severity = {"pass": "none", "unverified": "low", "unsupported": "medium", "fail": "high"}[verdict]
    if own_verdict == "scope_creep":
        severity = "medium"  # unwanted, but not wrong
    label = own_verdict.replace("_", " ").capitalize()
    return Finding(check, target, verdict, severity, f"{label}: {reason}" if reason else label,
                   evidence, location or Location(), method)


def _sorted(findings: List[Finding]) -> List[Finding]:
    return sorted(findings, key=lambda f: ORDER.index(f.verdict))


def from_code(state: dict) -> List[Finding]:
    lines = state["code_text"].splitlines()

    def at(number):
        return {"evidence": lines[number - 1].strip() if 0 < number <= len(lines) else "",
                "location": Location(line=number or None)}

    if state["syntax_error"]:
        number = state["code_analysis"].syntax_error_line or 0
        return [_finding("syntax", "Submitted code", "syntax_error",
                         f"{state['syntax_error']}. No other check was run", "deterministic", **at(number))]
    findings = []
    for r in state["import_results"] or []:
        findings.append(_finding("fabricated_api", f"import {r.module}", r.verdict.value,
                                 r.reason or f"found ({r.source})", "deterministic", **at(r.line)))
    for r in state["call_results"] or []:
        if not r.out_of_scope:
            findings.append(_finding("fabricated_api", f"{r.call_name}()", r.verdict.value, r.reason,
                                     "deterministic", **at(r.line)))
    for r in state["scope_results"] or []:
        findings.append(_finding("scope_creep", r.function_name, r.verdict, r.justification, "llm_judge", **at(r.line)))
    for r in state["deviation_results"] or []:
        findings.append(_finding("spec_deviation", r.function_name, r.verdict, r.reason, r.method, **at(r.line)))
    return _sorted(findings)


def from_claims(state: dict) -> List[Finding]:
    source = state["source"]

    def line(r):
        if source is None or not source.by_line or r.source_start is None:
            return None
        return source.text.count("\n", 0, r.source_start) + 1

    return _sorted([
        _finding("claims", r.claim, r.verdict, r.reason, r.method, r.quote or r.passage,
                 Location(line=line(r), page=r.page, start=r.source_start, end=r.source_end))
        for r in state["results"]
    ])


def from_citations(state: dict) -> List[Finding]:
    def evidence(r):
        if not r.record:
            return r.link
        years = ", ".join(map(str, r.record["years"]))
        return f"{', '.join(r.record['surnames'][:10])} ({years}). {r.record['title']}. {r.link}"

    return _sorted([
        _finding("citations", r.reference, r.verdict, r.reason, "deterministic", evidence(r),
                 Location(start=r.start, end=r.end))
        for r in state["results"]
    ])


ERROR_CHECKS = {
    "spec_parse_error": "parse_spec", "fabricated_api_error": "fabricated_api", "scope_creep_error": "scope_creep",
    "spec_deviation_error": "spec_deviation", "claims_error": "claims", "citations_error": "citations",
}


def errors(state: dict) -> List[dict]:
    return [{"check": check, "message": state[key]} for key, check in ERROR_CHECKS.items() if state.get(key)]


def notes(state: dict) -> List[str]:
    """Things that were deliberately left out, so that silence is not read as approval."""
    found = []
    skipped = [r.call_name for r in state.get("call_results") or [] if r.out_of_scope]
    if skipped:
        found.append(f"Not library calls, so not checked for fabrication: {', '.join(skipped)}")
    if state.get("scope_results") == [] or state.get("deviation_results") == []:
        if not state["syntax_error"] and not state["code_analysis"].functions:
            found.append("The code defines no functions, so there was nothing to compare with the spec")
        elif state.get("deviation_results") == []:
            found.append("The spec names none of the code's functions, so none was checked for spec deviation")
    if "claims" in state and not state["results"]:
        found.append("No factual statements were found in the text")
    if "references" in state and not state["results"]:
        found.append("No DOIs, arXiv IDs, URLs or titled references were found in the text")
    return found


def exit_code(findings: List[Finding], run_errors: List[dict]) -> int:
    """1 if anything failed or is unsupported, else 2 if a check could not run, else 0."""
    if any(f.verdict in ("fail", "unsupported") for f in findings):
        return 1
    return 2 if run_errors else 0


def to_dicts(findings: List[Finding]) -> List[dict]:
    return [asdict(f) for f in findings]
