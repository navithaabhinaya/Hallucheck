"""
The citations pipeline: extract references -> look up -> compare metadata.

No LLM is involved. Verdicts:
- verified:   found, and the title, authors and year given in the text match
- mismatch:   found, but at least one of them differs
- not_found:  the index has no such entry. That is not proof the reference is
              fake, and the reason says so
- unverified: the lookup failed, or there was too little to compare
"""

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import List, Optional, TypedDict
from urllib.parse import quote

from langgraph.graph import END, StateGraph

import config
from services import store
from services.http import BlockedAddress, LookupFailed, fetch_public_url, get_json, get_text
from services.runtime import current_run, ensure_run, plan, traced

NOT_PROOF = "This is not proof that the reference is fake: the index does not cover everything"
MAX_REFERENCES = 50
TITLE_MATCH = 0.85
SEARCH_MATCH = 0.90


@dataclass
class Reference:
    kind: str                       # doi | arxiv | url | title
    identifier: str                 # the DOI, arXiv ID, URL or title
    text: str                       # the line it was found on
    start: int
    end: int
    title: Optional[str] = None     # what the text claims
    year: Optional[int] = None
    surnames: List[str] = field(default_factory=list)


@dataclass
class Record:
    """What an index says about a reference."""
    title: str
    years: List[int]
    surnames: List[str]
    url: str


@dataclass
class CitationResult:
    reference: str
    kind: str
    verdict: str
    reason: str
    start: int
    end: int
    record: Optional[dict] = None
    link: str = ""


class CitationsState(TypedDict):
    text: str
    references: List[Reference]
    lookups: list
    results: List[CitationResult]
    citations_error: Optional[str]


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"<>\]}]+")
ARXIV = re.compile(r"(?:arxiv:\s*|arxiv\.org/(?:abs|pdf)/)(\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?(?:\.pdf)?", re.I)
URL = re.compile(r"https?://[^\s<>\"\]}]+")
YEAR = re.compile(r"(?<![\d./-])(1[89]\d\d|20\d\d)(?![\d/]|-\d)")
QUOTED = re.compile(r"[\"“]([^\"“”]{10,300})[\"”]")
# Authors (2017). Title. Venue. The title must start like one, so that
# "Smith (2020) says" in a sentence is not taken for a reference.
APA = re.compile(r"\((1[89]\d\d|20\d\d)[a-z]?\)[.,:]?\s+([\"“']?[A-Z0-9].{9,300}?)(?:[.?!](?:\s|$)|$)")
MARKER = re.compile(r"\s*(?:\[\d{1,3}\]|\d{1,3}[.)]|[-*•])\s+")


def _trim(match_text: str) -> str:
    """Drop punctuation that ends the sentence rather than the identifier."""
    text = match_text.rstrip(".,;:!?'*")
    while text.endswith(")") and text.count("(") < text.count(")"):
        text = text[:-1].rstrip(".,;:")
    return text


def _describe(line: str) -> dict:
    """The title, year and surnames a line gives for its reference."""
    marker = MARKER.match(line)
    body = line[marker.end():] if marker else line
    plain = URL.sub(" ", body)
    plain = DOI.sub(" ", ARXIV.sub(" ", plain))

    title, before = None, ""
    if apa := APA.search(plain):
        title, before = apa.group(2), plain[:apa.start()]
    elif quoted := QUOTED.search(plain):
        title, before = quoted.group(1), plain[:quoted.start()]
    years = YEAR.findall(plain)
    # Surnames in "LeCun, Y., Bengio, Y." or "Yann LeCun and Yoshua Bengio"
    before = re.sub(r"\bet al\b\.?|\band\b|&", ",", before)
    surnames = []
    if title and len(before) < 300:
        for part in before.split(","):
            words = [w for w in re.findall(r"[^\W\d_][\w'’-]+", part) if w[0].isupper()]
            if words:
                surnames.append(words[-1])
    return {"title": title.strip(" .,") if title else None,
            "year": int(apa.group(1)) if apa else (int(years[-1]) if years else None),
            "surnames": surnames[:20]}


def extract_references(text: str) -> List[Reference]:
    references, seen = [], set()

    def add(kind, identifier, line, start, end, details):
        # The same DOI cited twice with different details is two things to check.
        key = (kind, identifier.lower(), details["title"], details["year"], tuple(details["surnames"]))
        if key not in seen and len(references) < MAX_REFERENCES:
            seen.add(key)
            references.append(Reference(kind, identifier, line.strip(), start, end, **details))

    for match in re.finditer(r"[^\n]+", text):
        line, offset = match.group(), match.start()
        found = []  # (kind, identifier, start, end)
        for m in ARXIV.finditer(line):
            found.append(("arxiv", m.group(1), m.start(), m.end()))
        for m in DOI.finditer(line):
            identifier = _trim(m.group())
            if not identifier.lower().startswith("10.48550/arxiv."):
                found.append(("doi", identifier, m.start(), m.start() + len(identifier)))
            elif not any(f[0] == "arxiv" for f in found):
                found.append(("arxiv", identifier[len("10.48550/arxiv."):], m.start(), m.start() + len(identifier)))
        for m in URL.finditer(line):
            address = _trim(m.group())
            # A link to a DOI or arXiv entry is that entry, not a web page.
            if not any(s < m.end() and m.start() < e for _, _, s, e in found):
                found.append(("url", address, m.start(), m.start() + len(address)))

        details = _describe(line)
        # With several references on a line, we can't tell whose title it is.
        shared = {"title": None, "year": None, "surnames": []}
        for kind, identifier, start, end in found:
            add(kind, identifier, line, offset + start, offset + end, details if len(found) == 1 else shared)
        looks_like_reference = APA.search(line) or (details["title"] and details["year"] and details["surnames"])
        if not found and details["title"] and looks_like_reference:
            at = line.find(details["title"])
            add("title", details["title"], line, offset + at, offset + at + len(details["title"]), details)
    return references


# ---------------------------------------------------------------------------
# Lookup: each returns matching Records; an empty list is a definite "no such entry"
# ---------------------------------------------------------------------------

def _crossref_record(item: dict) -> Record:
    years = {item[k]["date-parts"][0][0] for k in ("issued", "published-print", "published-online", "published")
             if item.get(k, {}).get("date-parts", [[None]])[0][:1] not in ([], [None])}
    title = " ".join(item.get("title") or [])
    if item.get("subtitle"):
        title += ": " + " ".join(item["subtitle"])
    return Record(
        title=html.unescape(re.sub(r"<[^>]+>", "", title)),
        years=sorted(years),
        surnames=[a["family"] for a in item.get("author", []) if a.get("family")],
        url=f"https://doi.org/{item.get('DOI', '')}",
    )


def lookup_doi(doi: str) -> List[Record]:
    answer = get_json(f"{config.CROSSREF_URL}/works/{quote(doi, safe="/()")}")
    if answer:
        return [_crossref_record(answer["message"])]
    # Crossref is one of several DOI agencies, so ask the DOI system itself.
    handle = get_json(f"{config.DOI_URL}/{quote(doi, safe="/()")}")
    if handle and handle.get("responseCode") == 1:
        raise LookupFailed("the DOI exists, but it is registered outside Crossref, so its details were not compared")
    return []


def lookup_arxiv(identifier: str) -> List[Record]:
    text = get_text(config.ARXIV_URL, {"id_list": identifier})
    atom = "{http://www.w3.org/2005/Atom}"
    try:
        entry = ET.fromstring(text or "").find(f"{atom}entry")
    except ET.ParseError as e:
        raise LookupFailed("the answer could not be read") from e
    if entry is None or not entry.findtext(f"{atom}published"):
        return []
    dates = [entry.findtext(f"{atom}{k}") or "" for k in ("published", "updated")]
    return [Record(
        title=" ".join((entry.findtext(f"{atom}title") or "").split()),
        years=sorted({int(d[:4]) for d in dates if d}),
        surnames=[(a.findtext(f"{atom}name") or "").split()[-1] for a in entry.findall(f"{atom}author")
                  if (a.findtext(f"{atom}name") or "").split()],
        url=f"https://arxiv.org/abs/{identifier}",
    )]


def lookup_title(title: str) -> List[Record]:
    """Different papers can share a title, so return every close match."""
    answer = get_json(f"{config.CROSSREF_URL}/works", {"query.bibliographic": title, "rows": 20})
    records = [_crossref_record(i) for i in (answer or {}).get("message", {}).get("items", [])]
    return [r for r in records if similarity(title, r.title) >= SEARCH_MATCH]


LOOKUPS = {"doi": lookup_doi, "arxiv": lookup_arxiv, "title": lookup_title}


def _cached_lookup(reference: Reference) -> List[Record]:
    run = current_run()
    use_cache = run is None or run.use_cache
    key = reference.identifier.lower()
    if use_cache:
        cached = store.cache_get(reference.kind, key, config.LOOKUP_CACHE_DAYS)
        if cached is not None:
            return [Record(**r) for r in cached["records"]]
    records = LOOKUPS[reference.kind](reference.identifier)  # a failure raises, so it is not cached
    if use_cache:
        store.cache_put(reference.kind, key, {"records": [vars(r) for r in records]})
    return records


# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------

def _plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


def similarity(a: str, b: str) -> float:
    """1.0 for the same title. A title cited without its subtitle still matches."""
    a, b = _plain(a), _plain(b)
    if not a or not b:
        return 0.0
    if min(len(a), len(b)) >= 15 and (a.startswith(b) or b.startswith(a)):
        return 1.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def compare(reference: Reference, records: List[Record]) -> CitationResult:
    """Compare with the record that fits best."""
    differences, matched, record = min((_differences(reference, r) for r in records), key=lambda d: len(d[0]))
    if differences:
        verdict, reason = "mismatch", "The reference exists, but " + "; ".join(differences)
        if reference.kind == "title":
            reason = "No entry with this title fits. In the closest one, " + "; ".join(differences)
    elif matched:
        verdict, reason = "verified", f"Found, and the {', '.join(matched)} match"
    else:
        verdict, reason = "verified", "Found. The text gives no title, authors or year to compare"
    return _result(reference, verdict, reason, vars(record), record.url)


def _differences(reference: Reference, record: Record) -> tuple:
    differences, matched = [], []
    if reference.title:
        if similarity(reference.title, record.title) >= TITLE_MATCH:
            matched.append("title")
        else:
            differences.append(f"the title is '{record.title}'")
    if reference.year and record.years:
        # Preprint, online and print dates often differ by a year.
        if min(record.years) - 1 <= reference.year <= max(record.years) + 1:
            matched.append("year")
        else:
            differences.append(f"the year is {' or '.join(map(str, record.years))}, not {reference.year}")
    if reference.surnames and record.surnames:
        actual = {_plain(s) for s in record.surnames}
        wrong = [s for s in reference.surnames if not any(_plain(s) in a or a in _plain(s) for a in actual)]
        if wrong:
            differences.append(f"{', '.join(wrong)} not among the authors ({', '.join(record.surnames[:5])}"
                               f"{', ...' if len(record.surnames) > 5 else ''})")
        else:
            matched.append("authors")

    return differences, matched, record


def _result(reference, verdict, reason, record=None, link="") -> CitationResult:
    return CitationResult(reference.identifier, reference.kind, verdict, reason,
                          reference.start, reference.end, record, link)


def _check_url(reference: Reference) -> CitationResult:
    try:
        page = fetch_public_url(reference.identifier)
    except BlockedAddress as e:
        return _result(reference, "unverified", f"Not fetched: {e}")
    if page.status in (404, 410):
        return _result(reference, "not_found", f"The page does not exist now (HTTP {page.status}). "
                                               "It may have moved or been removed since")
    if page.status != 200:
        raise LookupFailed(f"HTTP {page.status}")
    match = re.search(r"<title[^>]*>(.*?)</title>", page.text, re.I | re.S)
    title = " ".join(html.unescape(match.group(1)).split())[:200] if match else ""
    return _result(reference, "verified",
                   "The page exists" + (f" (its title is '{title}')" if title else "")
                   + ". Whether it supports the text was not checked", link=reference.identifier)


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def node_extract(state: CitationsState) -> dict:
    return {"references": extract_references(state["text"])}


def node_look_up(state: CitationsState) -> dict:
    lookups, error = [], None
    for reference in state["references"]:
        try:
            lookups.append(_check_url(reference) if reference.kind == "url" else _cached_lookup(reference))
        except LookupFailed as e:
            lookups.append(e)
            if "outside Crossref" not in str(e):
                error = f"{reference.identifier}: {e}"
    return {"lookups": lookups, "citations_error": error}


def node_compare(state: CitationsState) -> dict:
    results = []
    for reference, found in zip(state["references"], state["lookups"]):
        if isinstance(found, CitationResult):
            results.append(found)
        elif isinstance(found, LookupFailed):
            results.append(_result(reference, "unverified", f"Could not be checked: {found}"))
        elif not found:
            index = "arXiv" if reference.kind == "arxiv" else "Crossref"
            results.append(_result(reference, "not_found", f"{index} has no such entry. {NOT_PROOF}"))
        else:
            results.append(compare(reference, found))
    return {"results": results}


def check_citations(text: str) -> CitationsState:
    """Run the citations pipeline. The entry point for the CLI, the API and evals."""
    steps = {"extract_references": node_extract, "look_up": node_look_up, "compare_metadata": node_compare}
    with ensure_run():
        plan(list(steps))
        graph = StateGraph(CitationsState)
        for name, node in steps.items():
            graph.add_node(name, traced(name, node))
        graph.set_entry_point("extract_references")
        graph.add_edge("extract_references", "look_up")
        graph.add_edge("look_up", "compare_metadata")
        graph.add_edge("compare_metadata", END)
        return graph.compile().invoke(
            {"text": text, "references": [], "lookups": [], "results": [], "citations_error": None})
