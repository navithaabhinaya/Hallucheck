"""
Command line for HalluCheck.

    hallucheck --spec spec.txt --code generated.py [--test-cases tests.json]
    hallucheck claims --text answer.md [--source report.pdf]
    hallucheck citations --text answer.md
    hallucheck doctor          what is set up, and how to fix what is not
    hallucheck build-sandbox   build the container image that runs test cases

Inside a clone, `python cli.py` works the same way.

- Exit codes: 1 = a problem was found, 2 = the tool could not do its job (a
  checker errored, or bad input files), 0 = neither. A problem wins over an
  error, because it is true whatever the broken checker would have said.
  Unverified results alone exit 0, but their number is printed. This lets a CI
  step gate on the exit code without parsing any output.
- Test cases are optional and live in their own file: a spec and generated
  code are natural inputs, while test cases are not always available.
- --json prints every finding in the format the API uses.
"""

import argparse
import json
import sys
from pathlib import Path

from services import findings as fmt


def fail(message: str):
    print(f"Error: {message}", file=sys.stderr)
    sys.exit(2)


def read_text(path: str, what: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        fail(f"could not read the {what} file {path}: {e}")


def parse_test_cases(raw) -> list:
    """
    Expected shape:
    [{"function_name": "is_palindrome", "args": ["racecar"], "kwargs": {}, "expected_output": true}, ...]
    """
    from agents.spec_deviation_checker import TestCase

    return [
        TestCase(
            function_name=tc["function_name"],
            args=tuple(tc.get("args", [])),
            kwargs=dict(tc.get("kwargs", {})),
            expected_output=tc["expected_output"],
        )
        for tc in raw
    ]


def finish(state: dict, findings: list, as_json: bool, report) -> None:
    errors = fmt.errors(state)
    code = fmt.exit_code(findings, errors)
    unverified = sum(f.verdict == "unverified" for f in findings)
    if as_json:
        print(json.dumps({
            "exit_code": code, "unverified_count": unverified, "syntax_error": state.get("syntax_error"),
            "findings": fmt.to_dicts(findings), "errors": errors, "notes": fmt.notes(state),
        }, indent=2))
    else:
        report()
        print(f"Unverified results: {unverified}")
    sys.exit(code)


def code_command(argv: list) -> None:
    parser = argparse.ArgumentParser(
        prog="hallucheck", description="Check AI-generated Python code against its spec.",
        epilog="Other commands: claims, citations, doctor, build-sandbox. Add --help to any of them.")
    parser.add_argument("--spec", help="plain-English spec (text file). Only `--checks fabricated_api` works without one")
    parser.add_argument("--code", required=True, help="AI-generated Python file")
    parser.add_argument("--test-cases", help="JSON file of test cases, run in the sandbox")
    parser.add_argument("--checks", default="fabricated_api,scope_creep,spec_deviation",
                        help="comma-separated checks to run (default: all). fabricated_api needs no API key")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)

    from agents.orchestrator import print_report, run_pipeline

    checks = [c.strip() for c in args.checks.split(",")]
    if not args.spec and checks != ["fabricated_api"]:
        parser.error("--spec is required, except with --checks fabricated_api")
    spec, code = read_text(args.spec, "spec") if args.spec else "", read_text(args.code, "code")
    test_cases = None
    if args.test_cases:
        try:
            test_cases = parse_test_cases(json.loads(read_text(args.test_cases, "test case")))
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            fail(f"could not read test cases from {args.test_cases}: {e!r}")
    try:
        state = run_pipeline(spec, code, test_cases, checks)
    except ValueError as e:
        fail(str(e))
    finish(state, fmt.from_code(state), args.json, lambda: print_report(state))


def document_command(name: str, argv: list) -> None:
    parser = argparse.ArgumentParser(prog=f"hallucheck {name}")
    parser.add_argument("--text", required=True, help="the AI-written text (text or Markdown file)")
    if name == "claims":
        parser.add_argument("--source", help="source document: PDF, DOCX, TXT or MD. Without one, "
                                             "every claim is unverified")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    text = read_text(args.text, "text")

    if name == "claims":
        from documents.extract import DocumentError, extract
        from documents.pipeline import check_claims

        source = None
        if args.source:
            try:
                source = extract(args.source, Path(args.source).read_bytes())
            except (OSError, DocumentError) as e:
                fail(f"could not use the source document: {e}")
        state = check_claims(text, source)
        findings = fmt.from_claims(state)
    else:
        from documents.citations import check_citations

        state = check_citations(text)
        findings = fmt.from_citations(state)

    def report():
        for f in findings:
            page = f" (page {f.location.page})" if f.location.page else ""
            print(f"[{f.verdict.upper()}] {f.target}\n    {f.reason}")
            if f.evidence:
                print(f"    Evidence{page}: {f.evidence[:300]}")
        for error in fmt.errors(state):
            print(f"ERROR in {error['check']}: {error['message']}")
        for note in fmt.notes(state):
            print(f"Note: {note}")

    finish(state, findings, args.json, report)


def doctor_command() -> None:
    from services.health import problems, report

    print(report())
    sys.exit(2 if problems() else 0)


def build_sandbox_command() -> None:
    import subprocess

    from sandbox import client

    try:
        client.build()
    except (client.SandboxUnavailable, subprocess.CalledProcessError) as e:
        fail(f"the sandbox image was not built: {e}")
    print("The sandbox image is ready.")


def main() -> None:
    command, rest = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if command in ("claims", "citations"):
        document_command(command, rest)
    elif command == "doctor":
        doctor_command()
    elif command == "build-sandbox":
        build_sandbox_command()
    else:
        code_command(sys.argv[1:])


def run() -> None:
    """Entry point. A crash is a tool error (2), never "problem found" (1)."""
    try:
        main()
    except Exception as e:
        fail(f"HalluCheck crashed, so nothing was decided about your input: {e!r}")


if __name__ == "__main__":
    run()
