"""
Spec Parser Agent

Takes a plain-English requirement/spec and breaks it into a structured,
checkable list of criteria: what functions/behavior are actually asked for.

This is the "ground truth" the verifier will later compare generated code
against -- so the quality of this parsing directly determines how good your
scope-creep and spec-deviation checks can be.
"""

from dataclasses import dataclass, field
from typing import List

from langchain_core.prompts import ChatPromptTemplate

from config import PROMPT_VERSION
from services.llm import TEXT, LLMBadOutput, ask_json, object_schema


@dataclass
class SpecCriterion:
    """A single, atomic requirement extracted from the spec."""
    id: str
    description: str
    kind: str  # "function" | "behavior" | "constraint"


@dataclass
class ParsedSpec:
    raw_spec: str
    criteria: List[SpecCriterion] = field(default_factory=list)
    prompt_version: str = PROMPT_VERSION


SPEC_PARSE_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are a precise requirements analyst. Given a plain-English \
coding spec, extract the ATOMIC list of things being asked for. Do not infer \
anything beyond what's explicitly stated or clearly implied.

For each item, classify it as one of:
- "function": a specific function/method that should exist
- "behavior": something the code should do (e.g. "handle empty input")
- "constraint": a limit or rule (e.g. "must not use external libraries")

Respond ONLY with valid JSON, no markdown fences, no preamble, in this exact shape:
{{"criteria": [{{"id": "c1", "description": "...", "kind": "function"}}, ...]}}"""),
    ("human", "{spec}"),
])


ANSWER_SCHEMA = object_schema(criteria={"type": "array", "minItems": 1, "items": object_schema(
    id=TEXT, description=TEXT, kind={"enum": ["function", "behavior", "constraint"]})})


def parse_spec(spec_text: str) -> ParsedSpec:
    """
    Parse a plain-English spec into structured criteria.

    Example:
        >>> result = parse_spec("Write a function that reverses a string.")
        >>> result.criteria[0].description
        'A function that reverses a string'
    """
    parsed = ask_json(SPEC_PARSE_PROMPT, {"spec": spec_text}, task="spec_parser", schema=ANSWER_SCHEMA)
    try:
        criteria = [
            SpecCriterion(id=str(c.get("id", i)), description=c["description"], kind=c.get("kind", "behavior"))
            for i, c in enumerate(parsed["criteria"], 1)
        ]
    except (KeyError, TypeError, AttributeError) as e:
        raise LLMBadOutput(f"The spec parser's answer has the wrong shape: {e!r}") from e
    return ParsedSpec(raw_spec=spec_text, criteria=criteria)


if __name__ == "__main__":
    # Quick manual test -- run `python -m agents.spec_parser`
    sample_spec = (
        "Write a function `is_palindrome(s: str) -> bool` that checks if a "
        "string is a palindrome, ignoring case and spaces. Do not use any "
        "external libraries."
    )
    result = parse_spec(sample_spec)
    print(f"Parsed {len(result.criteria)} criteria:")
    for c in result.criteria:
        print(f"  [{c.kind}] {c.description}")
