"""
Central config for HalluCheck. Every value can be overridden by an environment
variable or a `.env` file.
"""

import os
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

# Look in the current folder, then next to this file. An installed `hallucheck`
# command lives in site-packages, so the second alone would never find a .env.
load_dotenv(find_dotenv(usecwd=True))
load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
DEFAULT_MODELS = {
    # Gemini models are retired on a schedule. If you get a 404 for a model, see
    # https://ai.google.dev/gemini-api/docs/deprecations
    "gemini": "gemini-3.6-flash",
    "groq": "openai/gpt-oss-20b",
    "ollama": "qwen3:4b",
}
MODEL_NAME = os.getenv("LLM_MODEL") or DEFAULT_MODELS.get(LLM_PROVIDER, "")
OLLAMA_CONTEXT = int(os.getenv("OLLAMA_CONTEXT", "4096"))  # tokens; more needs more GPU memory
# Unset: Ollama decides. 0 = CPU only, which is faster than an old or throttled GPU.
OLLAMA_GPU_LAYERS = int(os.environ["OLLAMA_GPU_LAYERS"]) if os.getenv("OLLAMA_GPU_LAYERS") else None
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "120"))
LLM_RETRY_DELAYS = (2, 8)  # seconds to wait before each retry of a temporary failure

# Raise it when a prompt, or the way answers are read, changes. Cached answers,
# saved benchmark progress and published scores belong to one version, so old and
# new results are never mixed.
PROMPT_VERSION = "v3"
# Checks that changed on their own, so that the scores of the others stay valid.
CHECK_VERSIONS = {"spec_deviation": "v4"}  # v4: answers may be 1000 tokens long, not 300

# Longest answer of the spec-deviation judge, for local models only (see services/llm.py).
SPEC_DEVIATION_MAX_TOKENS = 1000


def version_of(check: str) -> str:
    return CHECK_VERSIONS.get(check, PROMPT_VERSION)


# Timeout for live PyPI lookups (fabricated-API checking) — keep short so a
# slow/unreachable network doesn't stall the whole verification pipeline.
PYPI_LOOKUP_TIMEOUT_SECONDS = 5
INTROSPECTION_TIMEOUT_SECONDS = 30

# Sandbox
CONTAINER_ENGINE = os.getenv("HALLUCHECK_CONTAINER_ENGINE")  # docker or podman; found automatically
SANDBOX_IMAGE = "hallucheck-sandbox:1"
SANDBOX_TIMEOUT_SECONDS = 10
SANDBOX_MEMORY = "256m"

# Documents
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_TEXT_CHARS = 100_000
CLAIMS_PER_CALL = 5
CROSSREF_URL = os.getenv("CROSSREF_URL", "https://api.crossref.org")
ARXIV_URL = os.getenv("ARXIV_URL", "https://export.arxiv.org/api/query")
DOI_URL = os.getenv("DOI_URL", "https://doi.org/api/handles")

# Local data (run history and cache)
DATA_DIR = Path(os.getenv("HALLUCHECK_HOME", Path.home() / ".hallucheck"))
LOOKUP_CACHE_DAYS = 7

# API and UI
API_HOST = "127.0.0.1"
API_PORT = int(os.getenv("HALLUCHECK_API_PORT", "8000"))
UI_PORT = int(os.getenv("HALLUCHECK_UI_PORT", "5173"))
