"""
Starts the sandbox container for one function and its test cases.

The container has no network, a read-only filesystem, no environment from the
host, an unprivileged user, and limits on time, memory and processes. The job
goes in on stdin, so no host directory is ever mounted.

Works with Docker or Podman. They take the same options, except where noted.
"""

import json
import shutil
import subprocess
import threading
import uuid
from functools import lru_cache
from pathlib import Path

import config

MAX_OUTPUT_BYTES = 1_000_000
BUILD_HINT = "run `hallucheck build-sandbox`"


class SandboxUnavailable(Exception):
    """The code was not run at all, so nothing can be said about it."""


def find_engine() -> str | None:
    if config.CONTAINER_ENGINE:
        return shutil.which(config.CONTAINER_ENGINE)
    return shutil.which("docker") or shutil.which("podman")


def status() -> dict:
    """What the Settings page and `hallucheck doctor` show."""
    engine = find_engine()
    if not engine:
        return {"ready": False, "engine": None, "detail": "Docker or Podman is not installed"}
    name = Path(engine).name
    try:
        if subprocess.run([engine, "info"], capture_output=True, timeout=20).returncode:
            return {"ready": False, "engine": name, "detail": f"{name} is installed but not running"}
        if subprocess.run([engine, "image", "inspect", config.SANDBOX_IMAGE], capture_output=True, timeout=20).returncode:
            return {"ready": False, "engine": name, "detail": f"The sandbox image is not built: {BUILD_HINT}"}
    except (OSError, subprocess.TimeoutExpired):
        return {"ready": False, "engine": name, "detail": f"{name} did not respond"}
    return {"ready": True, "engine": name, "detail": f"{name} is ready"}


@lru_cache(maxsize=1)
def _ready_engine() -> str:
    """Only success is remembered: lru_cache does not store exceptions."""
    state = status()
    if not state["ready"]:
        raise SandboxUnavailable(state["detail"])
    return find_engine()


def build(quiet: bool = False) -> None:
    engine = find_engine()
    if not engine:
        raise SandboxUnavailable("Docker or Podman is not installed")
    subprocess.run([engine, "build", *(["-q"] if quiet else []), "-t", config.SANDBOX_IMAGE,
                    str(Path(__file__).parent)], check=True)


def command(engine: str, name: str) -> list:
    return [
        engine, "run", "--rm", "--interactive", "--name", name,
        "--network", "none",
        "--read-only",
        # Docker keeps /dev/shm writable even with --read-only. "none" leaves it unmounted.
        "--ipc", "none",
        # Podman alone would add writable folders such as /tmp to a read-only container.
        *(["--read-only-tmpfs=false"] if Path(engine).name == "podman" else []),
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--memory", config.SANDBOX_MEMORY, "--memory-swap", config.SANDBOX_MEMORY,
        "--cpus", "1", "--pids-limit", "64",
        "--log-driver", "none",
        config.SANDBOX_IMAGE,
    ]


def run_function(code: str, function: str, cases: list) -> dict:
    """
    Run `function` against cases of (args, kwargs, expected).

    Returns the runner's {"error": ...} or {"failures": [...]}. Raises
    SandboxUnavailable if the code could not be run.
    """
    engine = _ready_engine()
    name = f"hallucheck-{uuid.uuid4().hex[:12]}"
    job = json.dumps({"code": code, "function": function, "cases": [
        {"args": repr(tuple(a)), "kwargs": repr(k), "expected": repr(e)} for a, k, e in cases
    ]}).encode()

    process = subprocess.Popen(command(engine, name), stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    timed_out = threading.Event()

    def stop():
        timed_out.set()
        subprocess.run([engine, "kill", name], capture_output=True)
        process.kill()

    timer = threading.Timer(config.SANDBOX_TIMEOUT_SECONDS, stop)
    timer.start()
    try:
        try:
            process.stdin.write(job)
            process.stdin.close()
        except BrokenPipeError:
            pass  # the container failed to start; its exit code says why
        output = process.stdout.read(MAX_OUTPUT_BYTES + 1)
        if len(output) > MAX_OUTPUT_BYTES:
            stop()
            return {"error": "Code produced too much output"}
        errors = process.stderr.read(2000).decode(errors="replace").strip()
        exit_code = process.wait()
    finally:
        timer.cancel()
        process.stdout.close()
        process.stderr.close()

    if timed_out.is_set():
        return {"error": f"Stopped after the {config.SANDBOX_TIMEOUT_SECONDS} second time limit"}
    if exit_code in (125, 126, 127):  # the engine's own failures
        raise SandboxUnavailable(f"The sandbox could not start: {errors[:300]}")
    try:
        outcome = json.loads(output)
    except ValueError:
        if exit_code == 137:
            return {"error": f"Stopped by the {config.SANDBOX_MEMORY} memory limit"}
        return {"error": f"Code ended the process early (exit code {exit_code})"}
    if "not_run" in outcome:
        raise SandboxUnavailable(outcome["not_run"])
    return outcome
