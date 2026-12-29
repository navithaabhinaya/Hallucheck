"""Phase 2: submitted code is contained. These use the real container."""

import os
import time

import pytest

import config
from sandbox import client

real = pytest.mark.sandbox
# CI sets REQUIRE_SANDBOX, so that a broken image fails there instead of being skipped.
needs_engine = pytest.mark.skipif(not client.status()["ready"] and not os.getenv("REQUIRE_SANDBOX"),
                                  reason=client.status()["detail"])


def run(code, args=(), expected=None):
    return client.run_function(code, "f", [(args, {}, expected)])


@real
@needs_engine
def test_correct_and_wrong_results():
    assert run("def f(x):\n    return x + 1", (1,), 2) == {"failures": []}
    assert "expected 3, got 2" in run("def f(x):\n    return x + 1", (1,), 3)["failures"][0]


@real
@needs_engine
def test_infinite_loop_is_stopped(monkeypatch):
    monkeypatch.setattr(config, "SANDBOX_TIMEOUT_SECONDS", 3)
    start = time.monotonic()
    assert "time limit" in run("def f():\n    while True: pass")["error"]
    assert time.monotonic() - start < 15


@real
@needs_engine
@pytest.mark.parametrize("path", ["/evil.txt", "/tmp/evil.txt", "/dev/shm/evil.txt", "/var/tmp/evil.txt"])
def test_file_write_is_blocked(path):
    outcome = run(f"def f():\n    open({path!r}, 'w').write('x')\n    return 'written'", (), "written")
    assert "failures" in outcome, f"The code did not run to the end: {outcome}"
    assert outcome["failures"], f"The sandbox let submitted code write to {path}"
    # A folder that does not exist cannot be written to either.
    blocked = ("Read-only file system", "Permission denied", "No such file or directory")
    assert any(reason in outcome["failures"][0] for reason in blocked), outcome["failures"][0]


@pytest.mark.parametrize("engine", ["/usr/bin/docker", "/usr/bin/podman"])
def test_both_engines_get_the_options_that_block_writes(engine):
    command = client.command(engine, "name")
    assert "--read-only" in command and command[command.index("--ipc") + 1] == "none"
    assert ("--read-only-tmpfs=false" in command) == engine.endswith("podman")  # Docker has no such option


@real
@needs_engine
def test_network_call_is_blocked():
    code = "import socket\ndef f():\n    socket.create_connection(('1.1.1.1', 53), timeout=3)\n    return 'connected'"
    assert "raised OSError" in run(code, (), "connected")["failures"][0]


@real
@needs_engine
def test_host_secrets_and_files_are_not_visible(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "top-secret")
    code = ("import os, pathlib\ndef f():\n"
            "    return 'top-secret' in str(os.environ), pathlib.Path('/home').is_dir() and os.listdir('/home'), os.getuid()")
    assert run(code, (), (False, [], 65534)) == {"failures": []}


@real
@needs_engine
def test_memory_limit():
    outcome = run("def f():\n    return len(bytearray(10**9))", (), 0)
    assert "memory limit" in outcome.get("error", "") or "MemoryError" in str(outcome)


@real
@needs_engine
def test_fork_bomb_exit_and_noise_are_contained(monkeypatch):
    monkeypatch.setattr(config, "SANDBOX_TIMEOUT_SECONDS", 5)
    assert run("import os\ndef f():\n    while True: os.fork()").keys() & {"error", "failures"}
    assert "exit code 7" in run("import os\ndef f():\n    os._exit(7)")["error"]
    assert run("def f():\n    print('x' * 5_000_000)\n    return 1", (), 1) == {"failures": []}


def test_without_an_engine_nothing_runs_and_the_result_says_so(monkeypatch, llm):
    from agents.code_analyzer import analyze_code
    from agents.spec_deviation_checker import TestCase as Case, check_spec_deviation

    def unavailable(*args):
        raise client.SandboxUnavailable("Docker or Podman is not installed")

    monkeypatch.setattr(client, "run_function", unavailable)
    code = "def f():\n    return 1"
    llm.replies["spec_deviation_checker"] = '{"verdict": "pass", "reason": "returns 1"}'
    [result] = check_spec_deviation("Write `f()`", analyze_code(code).functions, code,
                                    [Case("f", (), {}, 1)])
    assert result.method == "llm_judge"
    assert "not run (Docker or Podman is not installed)" in result.reason


def test_status_when_no_engine_is_installed(monkeypatch):
    monkeypatch.setattr(client, "find_engine", lambda: None)
    assert client.status() == {"ready": False, "engine": None, "detail": "Docker or Podman is not installed"}


@real
@needs_engine
def test_code_needing_a_package_the_sandbox_lacks_is_not_a_failure():
    with pytest.raises(client.SandboxUnavailable, match="no 'pandas' package"):
        run("import pandas\ndef f(): ...")
    assert run("import numpy as np\ndef f():\n    return int(np.sum([1, 2]))", (), 3) == {"failures": []}
