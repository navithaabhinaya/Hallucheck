"""
The local API. Start it with `python -m api.main`.

It listens on 127.0.0.1 only. Other websites open in the same browser could
still send it requests, so it also refuses foreign origins and host names.
Routes only translate HTTP: all checking happens in the pipelines.
"""

from contextlib import asynccontextmanager
from typing import List

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

import config
from agents.orchestrator import run_pipeline
from agents.spec_deviation_checker import TestCase
from api import runs
from api.schemas import CitationsRequest, CodeCheckRequest, RunCreated, RunOut, RunSummary, Trace
from documents.citations import check_citations
from documents.extract import DocumentError, extract, pasted
from documents.pipeline import check_claims
from eval import results_file
from services import findings as fmt
from services import health, store

ORIGINS = [f"http://localhost:{config.UI_PORT}", f"http://127.0.0.1:{config.UI_PORT}"]
MAX_BODY_BYTES = config.MAX_UPLOAD_BYTES + 2 * 1024 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI):
    runs.mark_interrupted()
    yield


app = FastAPI(title="HalluCheck", lifespan=lifespan)


@app.middleware("http")
async def guard(request: Request, call_next):
    # CORS only stops other sites from READING answers. A plain form post from
    # another site would still start a run, so refuse foreign origins outright.
    origin = request.headers.get("origin")
    if origin and origin not in ORIGINS:
        return JSONResponse({"detail": "This origin is not allowed"}, 403)
    length = request.headers.get("content-length", "")
    if request.method == "POST" and not length.isdigit():
        return JSONResponse({"detail": "A Content-Length header is required"}, 411)
    if length.isdigit() and int(length) > MAX_BODY_BYTES:
        return JSONResponse({"detail": f"The upload is larger than {config.MAX_UPLOAD_BYTES // 2**20} MB"}, 413)
    return await call_next(request)


app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET", "POST", "DELETE"],
                   allow_headers=["Content-Type"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError):
    """One readable sentence per problem, without echoing the input back."""
    problems = [f"{'.'.join(str(p) for p in e['loc'][1:]) or 'body'}: {e['msg']}" for e in error.errors()[:5]]
    return JSONResponse({"detail": "; ".join(problems)}, 422)


@app.post("/checks/code", response_model=RunCreated, status_code=202)
def check_code(body: CodeCheckRequest):
    cases = [TestCase(c.function_name, tuple(c.args), c.kwargs, c.expected_output) for c in body.test_cases]
    uses_llm = bool({"scope_creep", "spec_deviation"} & set(body.checks))
    return {"run_id": runs.start(
        "code", body.spec, list(dict.fromkeys(body.checks)), uses_llm,
        lambda: run_pipeline(body.spec, body.code, cases, body.checks), fmt.from_code)}


@app.post("/checks/claims", response_model=RunCreated, status_code=202)
def check_document_claims(
    text: str = Form(min_length=1, max_length=config.MAX_TEXT_CHARS),
    source: UploadFile | None = File(default=None),
    source_pasted: bool = Form(default=False),
):
    document = None
    if source is not None and source.filename:
        # Extract now, so that an unusable file is an immediate, clear error.
        # Closing deletes the temporary copy; only the text is used after this.
        try:
            content = source.file.read(config.MAX_UPLOAD_BYTES + 1)
            document = pasted(content) if source_pasted else extract(source.filename, content)
        except DocumentError as e:
            raise HTTPException(422, str(e)) from e
        finally:
            source.file.close()
    return {"run_id": runs.start("claims", text, ["claims"], document is not None,
                                 lambda: check_claims(text, document), fmt.from_claims)}


@app.post("/checks/citations", response_model=RunCreated, status_code=202)
def check_document_citations(body: CitationsRequest):
    return {"run_id": runs.start("citations", body.text, ["citations"], False,
                                 lambda: check_citations(body.text), fmt.from_citations)}


def _run_or_404(run_id: str) -> dict:
    run = store.get_run(run_id)
    if run is None:
        raise HTTPException(404, "There is no run with this ID")
    return run


@app.get("/runs", response_model=List[RunSummary])
def list_runs():
    return store.list_runs()


@app.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: str):
    return _run_or_404(run_id)


@app.get("/runs/{run_id}/trace", response_model=Trace)
def get_trace(run_id: str):
    return {"run_id": run_id, "steps": _run_or_404(run_id)["trace"]}


@app.delete("/runs/{run_id}", status_code=204)
def delete_run(run_id: str):
    if not store.delete_run(run_id):
        raise HTTPException(404, "There is no run with this ID")


@app.get("/evaluations/latest")
def latest_evaluation():
    return {"checks": results_file.load(), "benchmarks": results_file.load_benchmarks()}


@app.get("/health")
def get_health():
    return {"status": "ok", **health.status(), "cache_entries": store.cache_size()}


@app.delete("/cache")
def clear_cache():
    return {"deleted": store.cache_clear()}


def main() -> None:
    import uvicorn
    uvicorn.run(app, host=config.API_HOST, port=config.API_PORT, log_level="warning")


if __name__ == "__main__":
    main()
