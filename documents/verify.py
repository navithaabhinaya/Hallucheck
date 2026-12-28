"""
Checks the judge's work in plain code, because a model can invent a quote or
miss a wrong number.
"""

import re
from typing import List, Optional, Tuple

from documents.extract import Document

NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
MONTHS = "january february march april may june july august september october november december".split()
MIN_QUOTE_CHARS = 8


def _normalise(text: str) -> Tuple[str, List[int]]:
    """Lowercase, one kind of quote and dash, single spaces. Also returns where
    each character came from, so a match can be shown in the original."""
    same = {"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-", "\u00a0": " ", "\u00ad": ""}
    out, origin = [], []
    for i, char in enumerate(text):
        char = same.get(char, char)
        if char.isspace():
            char = " "
            if out and out[-1] == " ":
                continue
        for c in char.lower():
            out.append(c)
            origin.append(i)
    return "".join(out), origin


def find_quote(quote: str, document: Document) -> Optional[Tuple[int, int, int]]:
    """(page, start, end) of the quote in the source, or None if it is not there."""
    wanted = _normalise(quote)[0].strip().strip("\"'. ")
    if len(wanted) < MIN_QUOTE_CHARS:
        return None
    for number, page in enumerate(document.pages, 1):
        text, origin = _normalise(page)
        at = text.find(wanted)
        if at >= 0:
            return number, origin[at], origin[at + len(wanted) - 1] + 1
    return None


def _numbers(text: str) -> set:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower())
    found = {n.rstrip("0").rstrip(".") if "." in n else n.lstrip("0") or "0" for n in re.findall(r"\d+(?:\.\d+)?", text)}
    return found | {NUMBER_WORDS[w] for w in re.findall(r"[a-z]+", text) if w in NUMBER_WORDS}


def _months(text: str) -> set:
    # "May" and "March" are also ordinary words, so only count capitalised months.
    return {w.lower() for w in re.findall(r"\b[A-Z][a-z]+\b", text) if w.lower() in MONTHS}


def _names(text: str) -> set:
    """Capitalised words that do not start the sentence."""
    words = re.findall(r"(?<=[\w,;:] )[A-Z][\w'’-]*[a-z]\w*", text)
    return {re.sub(r"['’]s$", "", w).lower() for w in words} - set(MONTHS)


def missing_details(claim: str, evidence: str) -> List[str]:
    """Numbers, months and names in the claim that the evidence never mentions."""
    evidence_text = _normalise(evidence)[0]
    wanted = _numbers(claim)
    if not re.search(r"(?<![\d.,])1(?![.,]?\d)", claim):
        wanted.discard("1")  # the word "one" is rarely a count ("one of the ...")
    missing = sorted(wanted - _numbers(evidence))
    missing += sorted(_months(claim) - {m for m in MONTHS if m in evidence_text or re.search(rf"\b{m[:3]}\b", evidence_text)})
    missing += sorted(n for n in _names(claim) if n not in evidence_text)
    return missing
