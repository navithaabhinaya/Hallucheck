"""
The claims pipeline: split claims -> retrieve -> judge -> verify quotes.

Text extraction happens before this, so that a bad file is a clear error
instead of a run. Verdict rules:

- No source: every claim is "unverified". Nothing was checked.
- No passage shares a word with the claim: "unsupported", without an LLM call.
- The judge's quote is not in the source: "unverified". Its verdict rests on
  evidence that does not exist.
- "supported", but a number, month or name in the claim is in none of the
  passages it was judged on: "unsupported". Derived figures (a sum the source
  does not state) end up here too, and the reason names the detail.
"""

from dataclasses import dataclass
from typing import List, Optional, TypedDict

from langgraph.graph import END, StateGraph

from documents.claims import Claim, split_claims
from documents.extract import Document
from documents.judge import Judgment, batches, judge_claims
from documents.retrieve import Index, Passage, split_passages
from documents.verify import find_quote, missing_details
from services.llm import LLMError
from services.runtime import ensure_run, plan, traced


@dataclass
class ClaimResult:
    claim: str
    start: int                 # position in the checked text
    end: int
    verdict: str               # supported | contradicted | unsupported | unverified
    reason: str
    method: str                # llm_judge | deterministic
    quote: str = ""            # as it appears in the source
    passage: str = ""
    page: Optional[int] = None  # None if the source has no page numbers
    source_start: Optional[int] = None
    source_end: Optional[int] = None


class ClaimsState(TypedDict):
    text: str
    source: Optional[Document]
    claims: List[Claim]
    passages: List[List[Passage]]
    judgments: List[Optional[Judgment]]   # None where no LLM verdict was needed
    results: List[ClaimResult]
    claims_error: Optional[str]


def node_split_claims(state: ClaimsState) -> dict:
    return {"claims": split_claims(state["text"])}


def node_retrieve(state: ClaimsState) -> dict:
    index = Index(split_passages(state["source"]))
    return {"passages": [index.search(c.text) for c in state["claims"]]}


def node_judge(state: ClaimsState) -> dict:
    judgments: List[Optional[Judgment]] = [None] * len(state["claims"])
    error = None
    for batch in batches([i for i, found in enumerate(state["passages"]) if found]):
        try:
            answers = judge_claims([state["claims"][i] for i in batch], [state["passages"][i] for i in batch])
        except LLMError as e:
            error = str(e)
            answers = [Judgment("unverified", "", f"Not judged: {e}")] * len(batch)
        for i, answer in zip(batch, answers):
            judgments[i] = answer
    return {"judgments": judgments, "claims_error": error}


def node_verify(state: ClaimsState) -> dict:
    if state["source"] is None:
        return {"results": [
            ClaimResult(c.text, c.start, c.end, "unverified", "No source document was given", "deterministic")
            for c in state["claims"]
        ]}
    return {"results": [
        _verify(claim, found, judgment, state["source"])
        for claim, found, judgment in zip(state["claims"], state["passages"], state["judgments"])
    ]}


def _verify(claim: Claim, found: List[Passage], judgment: Optional[Judgment], source: Document) -> ClaimResult:
    result = ClaimResult(claim.text, claim.start, claim.end, "unsupported",
                         "Nothing in the source mentions this", "deterministic")
    if judgment is None:
        return result

    result.verdict, result.reason, result.method = judgment.verdict, judgment.reason, "llm_judge"
    _show(result, found[0], source)
    if judgment.verdict not in ("supported", "contradicted"):
        return result

    location = find_quote(judgment.quote, source)
    if location is None:
        result.verdict = "unverified"
        result.reason = f"The model said '{judgment.verdict}', but the quote it gave is not in the source"
        return result
    page, start, end = location
    result.quote = source.pages[page - 1][start:end]
    around = next((p for p in found if p.page == page and p.start <= start and end <= p.end), None)
    _show(result, around or Passage(result.quote, page, start, end), source)
    result.source_start, result.source_end = start, end

    if judgment.verdict == "supported":
        missing = missing_details(claim.text, " ".join(p.text for p in found) + " " + result.quote)
        if missing:
            result.verdict, result.method = "unsupported", "deterministic"
            result.reason = f"The source passages do not mention: {', '.join(missing)}"
    return result


def _show(result: ClaimResult, passage: Passage, source: Document) -> None:
    result.passage = passage.text
    result.page = passage.page if source.paged else None
    result.source_start, result.source_end = passage.start, passage.end


def check_claims(text: str, source: Optional[Document]) -> ClaimsState:
    """Run the claims pipeline. The entry point for the CLI, the API and evals."""
    steps = {"split_claims": node_split_claims, "retrieve": node_retrieve, "judge": node_judge,
             "verify_quotes": node_verify}
    if source is None:
        steps = {k: steps[k] for k in ("split_claims", "verify_quotes")}

    with ensure_run():
        plan(list(steps))
        graph = StateGraph(ClaimsState)
        previous = None
        for name, node in steps.items():
            graph.add_node(name, traced(name, node))
            if previous:
                graph.add_edge(previous, name)
            else:
                graph.set_entry_point(name)
            previous = name
        graph.add_edge(previous, END)
        return graph.compile().invoke({
            "text": text, "source": source, "claims": [], "passages": [], "judgments": [], "results": [],
            "claims_error": None,
        })
