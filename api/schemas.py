"""Request and response models."""

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

import config

CodeCheckName = Literal["fabricated_api", "scope_creep", "spec_deviation"]
Verdict = Literal["pass", "fail", "unsupported", "unverified"]


class TestCaseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    function_name: str = Field(min_length=1, max_length=200)
    args: List[Any] = []
    kwargs: Dict[str, Any] = {}
    expected_output: Any


class CodeCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spec: str = Field(min_length=1, max_length=config.MAX_TEXT_CHARS)
    code: str = Field(min_length=1, max_length=config.MAX_TEXT_CHARS)
    test_cases: List[TestCaseIn] = Field(default=[], max_length=200)
    checks: List[CodeCheckName] = Field(default=["fabricated_api", "scope_creep", "spec_deviation"], min_length=1)


class CitationsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=config.MAX_TEXT_CHARS)


class RunCreated(BaseModel):
    run_id: str


class LocationOut(BaseModel):
    line: Optional[int]
    page: Optional[int]
    start: Optional[int]
    end: Optional[int]


class FindingOut(BaseModel):
    check: str
    target: str
    verdict: Verdict
    severity: Literal["none", "low", "medium", "high"]
    reason: str
    evidence: str
    location: LocationOut
    method: Literal["deterministic", "test_execution", "llm_judge"]


class RunError(BaseModel):
    check: str
    message: str


class StepOut(BaseModel):
    name: str
    status: Literal["pending", "running", "done", "error", "skipped"]
    started_at: Optional[str]
    duration_ms: Optional[int]
    llm_calls: int
    error: Optional[str]


class RunSummary(BaseModel):
    id: str
    kind: Literal["code", "claims", "citations"]
    status: Literal["queued", "running", "done", "partial", "failed"]
    created_at: str
    title: str
    counts: Dict[Verdict, int]


class RunOut(RunSummary):
    findings: List[FindingOut]
    errors: List[RunError]
    notes: List[str]
    checks: List[str]
    model: Optional[str]          # None if this kind of run uses no LLM
    llm_calls: int
    latency_ms: Optional[int]
    trace: List[StepOut]


class Trace(BaseModel):
    run_id: str
    steps: List[StepOut]
