"""
The one place that talks to an LLM: Gemini (default), Groq or Ollama.

- Temporary failures (rate limit, timeout, 5xx) get a few retries with backoff.
- Any provider failure becomes LLMUnavailable, which checkers turn into
  "unverified". After one, the rest of the run fails fast instead of waiting
  through the same retries again.
- Answers are cached by a hash of (provider, model, prompt version, messages).
"""

import hashlib
import json
import time
import warnings

from langchain_core.prompts import ChatPromptTemplate

import config
from services import store
from services.runtime import current_run, current_step

TEMPORARY = {408, 409, 429, 500, 502, 503, 504}


class LLMError(Exception):
    """The LLM gave us nothing usable; the check it was for is unverified."""


class LLMUnavailable(LLMError):
    """No key, no network, no quota, or an unknown model."""


class LLMBadOutput(LLMError):
    """It answered, but not in the format we asked for."""


def object_schema(**properties) -> dict:
    """A JSON object that must have exactly these properties, in this order."""
    return {"type": "object", "required": list(properties), "properties": properties}


def tuple_schema(items: list) -> dict:
    """A JSON list with one entry per given schema, so none is skipped or repeated."""
    return {"type": "array", "prefixItems": items, "minItems": len(items), "maxItems": len(items)}


TEXT = {"type": "string"}


def missing_setup() -> str | None:
    """Why the configured provider cannot be used at all, or None."""
    keys = {"gemini": ("GEMINI_API_KEY", config.GEMINI_API_KEY), "groq": ("GROQ_API_KEY", config.GROQ_API_KEY)}
    if config.LLM_PROVIDER not in config.DEFAULT_MODELS:
        return f"LLM_PROVIDER is '{config.LLM_PROVIDER}', but it must be gemini, groq or ollama"
    if config.LLM_PROVIDER in keys and not keys[config.LLM_PROVIDER][1]:
        return f"{keys[config.LLM_PROVIDER][0]} is not set. Add it to .env, or set LLM_PROVIDER=ollama to use a local model"
    return None


def _chat_model(max_tokens: int = 900, schema: dict | None = None):
    # Imported here so that using one provider does not need the others.
    if config.LLM_PROVIDER == "groq":
        from langchain_groq import ChatGroq
        return ChatGroq(model=config.MODEL_NAME, api_key=config.GROQ_API_KEY, temperature=0, max_retries=0,
                        timeout=config.LLM_TIMEOUT_SECONDS,
                        model_kwargs={"response_format": {"type": "json_object"}})
    if config.LLM_PROVIDER == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(model=config.MODEL_NAME, base_url=config.OLLAMA_URL, temperature=0, format=schema or "json",
                          reasoning=False, num_ctx=config.OLLAMA_CONTEXT, num_predict=max_tokens,
                          num_gpu=config.OLLAMA_GPU_LAYERS, client_kwargs={"timeout": config.LLM_TIMEOUT_SECONDS})
    from langchain_google_genai import ChatGoogleGenerativeAI
    # Newer Gemini models ignore temperature and warn about it on every call.
    warnings.filterwarnings("ignore", message=".*fixed sampling defaults")
    return ChatGoogleGenerativeAI(model=config.MODEL_NAME, google_api_key=config.GEMINI_API_KEY, temperature=0,
                                  max_retries=0, timeout=config.LLM_TIMEOUT_SECONDS)


def _send(messages: list, task: str, max_tokens: int = 900, schema: dict | None = None):
    """One request. Tests replace this function; `task` tells them which reply to give."""
    return _chat_model(max_tokens, schema).invoke(messages).content


def _is_temporary(error: Exception) -> bool:
    seen = error
    while seen is not None:
        response = getattr(seen, "response", None)
        for code in (getattr(seen, "status_code", None), getattr(seen, "code", None),
                     getattr(response, "status_code", None)):
            if code in TEMPORARY:
                return True
        if isinstance(seen, (TimeoutError, ConnectionError)) or "Timeout" in type(seen).__name__:
            return True
        seen = seen.__cause__
    return "RESOURCE_EXHAUSTED" in str(error) or "429" in str(error)


def _extract_text(content) -> str:
    """Providers return either a string or a list of content blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(b if isinstance(b, str) else b.get("text", "") for b in content if isinstance(b, (str, dict)))
    raise LLMBadOutput(f"Unexpected response type {type(content).__name__}")


def _parse_json(text: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):  # some models add fences whatever they are told
        cleaned = cleaned.split("```")[1].removeprefix("json").strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise LLMBadOutput(f"The model did not return valid JSON: {text[:200]!r}") from e
    if not isinstance(parsed, dict):
        raise LLMBadOutput(f"The model did not return a JSON object: {text[:200]!r}")
    return parsed


def ask_json(prompt: ChatPromptTemplate, variables: dict, task: str, max_tokens: int = 900, schema: dict | None = None) -> dict:
    """
    Send a prompt and return the JSON object it answers with, or raise LLMError.

    max_tokens only applies to Ollama, where a small model can otherwise ramble
    for many minutes. Hosted models have their own limits, and may count hidden
    reasoning towards a cap.

    schema is a JSON schema that Ollama enforces while it writes. Without it, a
    small model given JSON input tends to copy it back instead of answering.
    """
    run = current_run()
    if run and run.llm_down:
        raise LLMUnavailable(run.llm_down)

    messages = prompt.format_messages(**variables)
    key = hashlib.sha256(json.dumps(
        [config.LLM_PROVIDER, config.MODEL_NAME, config.PROMPT_VERSION, [(m.type, m.content) for m in messages], schema]
    ).encode()).hexdigest()
    use_cache = run is None or run.use_cache
    if use_cache and (cached := store.cache_get("llm", key)) is not None:
        return cached

    try:
        content = _send_with_retries(messages, task, run, max_tokens, schema)
    except LLMUnavailable as e:
        if run:
            run.llm_down = str(e)
        raise
    answer = _parse_json(_extract_text(content))
    if use_cache:
        store.cache_put("llm", key, answer)
    return answer


def _send_with_retries(messages, task, run, max_tokens, schema):
    problem = missing_setup()
    if problem:
        raise LLMUnavailable(problem)
    for delay in (*config.LLM_RETRY_DELAYS, None):
        if run:
            run.count_llm_call(current_step())
        try:
            return _send(messages, task, max_tokens, schema)
        except Exception as e:
            if delay is None or not _is_temporary(e):
                raise LLMUnavailable(f"{config.LLM_PROVIDER} request failed: {str(e)[:300] or type(e).__name__}") from e
            time.sleep(delay)
