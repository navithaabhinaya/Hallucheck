"""
Splits text into single claims, with their positions.

Rules, not an LLM: it is free, repeatable, and every claim is an exact piece of
the user's text. The cost is that a sentence stating two facts stays one claim,
so it is only supported if all of it is.
"""

import re
from dataclasses import dataclass
from typing import List

ABBREVIATIONS = {
    "mr", "mrs", "ms", "dr", "prof", "st", "jr", "sr", "vs", "etc", "e.g", "i.e", "fig", "no", "vol", "al",
    "inc", "ltd", "co", "corp", "approx", "dept", "est", "u.s", "u.k", "a.m", "p.m", "gen", "sen", "rep", "gov",
}
MIN_WORDS = 3
# A reference list is checked by the citation check; its lines are not claims.
REFERENCE_LIST = re.compile(r"^[#*\s]*(?:references|bibliography|works cited|literature cited)[*:\s]*$", re.I | re.M)


@dataclass
class Claim:
    text: str
    start: int
    end: int


def split_claims(text: str) -> List[Claim]:
    claims = []
    reference_list = REFERENCE_LIST.search(text)
    end_of_prose = reference_list.start() if reference_list else len(text)
    for line in re.finditer(r"[^\n]+", text[:end_of_prose]):
        for start, end in _sentences(line.group()):
            piece = line.group()[start:end]
            # Leave out list markers, headings and quote marks around the claim.
            marker = re.match(r"\s*(?:[-*•>]\s+|\d{1,2}[.)]\s+|#+\s+)*", piece).end()
            body = piece[marker:].strip()
            if not _is_claim(body, heading=piece.lstrip().startswith("#")):
                continue
            begin = line.start() + start + marker + (len(piece[marker:]) - len(piece[marker:].lstrip()))
            claims.append(Claim(body, begin, begin + len(body)))
    return claims


def _sentences(line: str):
    start = 0
    for stop in re.finditer(r"[.!?]+[\"')\]”’]*(?=\s+[\"'(\[“‘]?[A-Z0-9])", line):
        words = line[start:stop.start()].split()
        last = words[-1].lower().lstrip("(\"'“") if words else ""
        is_initial = len(last) == 1 and last.isalpha()
        is_list_number = len(words) == 1 and last.isdigit()
        if stop.group().startswith(".") and (last in ABBREVIATIONS or is_initial or is_list_number):
            continue
        yield start, stop.end()
        start = stop.end()
    yield start, len(line)


def _is_claim(text: str, heading: bool) -> bool:
    """Questions, headings, lead-ins ("Here are three facts:") and fragments
    state nothing that could be checked."""
    return not heading and not text.endswith(("?", ":")) and len(re.findall(r"\w+", text)) >= MIN_WORDS
