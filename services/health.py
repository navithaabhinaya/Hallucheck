"""What is set up on this machine, and how to fix what is not."""

import socket

import requests

import config
from sandbox import client
from services import llm


def _llm_status() -> dict:
    where = {"gemini": "Google", "groq": "Groq", "ollama": None}.get(config.LLM_PROVIDER)
    status = {"provider": config.LLM_PROVIDER, "model": config.MODEL_NAME, "sends_text_to": where,
              "ready": True, "detail": "Ready"}
    problem = llm.missing_setup()
    if problem is None and config.LLM_PROVIDER == "ollama":
        try:
            models = requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=3).json().get("models", [])
            if config.MODEL_NAME not in {m["name"] for m in models} | {m["name"].removesuffix(":latest") for m in models}:
                problem = f"The model is not downloaded. Run `ollama pull {config.MODEL_NAME}`"
        except (requests.RequestException, ValueError):
            problem = f"Ollama is not running at {config.OLLAMA_URL}. Start it with `ollama serve`"
    elif problem is None:
        status["detail"] = "The key is set (it is only tested when a check runs)"
    if problem:
        status.update(ready=False, detail=problem)
    return status


def status() -> dict:
    return {"llm": _llm_status(), "sandbox": client.status()}


def port_in_use(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex((config.API_HOST, port)) == 0


def problems() -> list:
    state = status()
    found = []
    if not state["llm"]["ready"]:
        found.append(("LLM", state["llm"]["detail"],
                      "scope creep, claims, and spec deviation without test cases will be unverified"))
    if not state["sandbox"]["ready"]:
        found.append(("Sandbox", state["sandbox"]["detail"], "test cases will not be run"))
    for name, port, variable in (("API", config.API_PORT, "HALLUCHECK_API_PORT"),
                                 ("UI", config.UI_PORT, "HALLUCHECK_UI_PORT")):
        if port_in_use(port):
            found.append((f"{name} port", f"Port {port} is in use. Stop the program using it, or set {variable}",
                          f"the {name} will not start"))
    return found


def report() -> str:
    state, found = status(), problems()
    lines = [f"LLM:     {state['llm']['provider']} / {state['llm']['model']}",
             f"Sandbox: {state['sandbox']['detail']}"]
    for name, detail, effect in found:
        lines.append(f"\n[!] {name}: {detail}\n    Until then, {effect}.")
    lines.append("\nEverything is ready." if not found else
                 "\nFabricated-API and citation checks work without a key or a sandbox.")
    return "\n".join(lines)
