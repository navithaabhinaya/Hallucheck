# Architecture

```
React UI (127.0.0.1:5173)
   |  POST a check -> run_id, then poll GET /runs/{run_id}
   v
FastAPI (127.0.0.1:8000) ---- SQLite in ~/.hallucheck (runs, cached answers)
   |
   +-- Code pipeline       agents/      analyse -> fabricated APIs
   |                                            -> read spec -> scope
   |                                            -> spec deviation -> sandbox/
   +-- Claims pipeline     documents/   split -> retrieve -> judge -> verify quotes
   +-- Citations pipeline  documents/   extract -> look up -> compare

CLI (cli.py) ---- calls the same three pipelines
```

| Folder | Holds |
|---|---|
| `agents/` | The code checkers and their LangGraph pipeline |
| `documents/` | Text extraction, claims, retrieval, judging, citations |
| `sandbox/` | The container image that runs submitted code, and its client |
| `services/` | LLM client, HTTP client, cache and history, the shared `Finding` format |
| `api/` | Routes and schemas only. No checking logic |
| `frontend/` | The React app |
| `eval/` | Labelled cases, scorers, benchmarks, the CI gate |

## One result format

Each checker keeps its own verdicts. `services/findings.py` turns them into one
`Finding`, so the CLI, the API and the UI need one renderer.

| Finding | Code checks | Claims | Citations |
|---|---|---|---|
| `pass` | real, in scope, pass | supported | verified |
| `fail` | fabricated, scope creep, fail, syntax error | contradicted | mismatch |
| `unsupported` | - | unsupported | not found |
| `unverified` | unverified, uncertain | unverified | unverified |

The checker's own word stays at the start of `reason`.

## Why it is built this way

**Deterministic checks first, the model last.** A lookup or a test run is free,
repeatable and can be shown as evidence. The model only gets what is left.

**The model's evidence is checked.** For a claim, the model must quote the
source. Code then looks for that quote in the source, and for the claim's
numbers, dates and names in the passages. A verdict without a real quote
becomes "unverified".

**The model's answer is checked against a schema** before it is used or cached.
Broken, partial or empty answers become "unverified", with the reason.

**A failure is never a verdict.** A timeout, a rate limit or a missing key gives
"unverified". One failing checker gives a "partial" run with the other results.

**Submitted code runs only in a container.** It has no network, a read-only
filesystem, an unprivileged user, limits on time, memory and processes, and
nothing from the host. The API runs on the host and starts the containers. An
API in a container would need the Docker socket, which gives control of the
host.

**Library calls are checked in a child process with a timeout**, because
importing a module can run code or hang. A package is never installed in order
to check it: installing a made-up name is exactly how an attacker would get in.

**Background run and polling.** Model calls can outlast a request, and one user
does not need WebSockets.

**SQLite.** One local user and no server to manage.

**BM25 retrieval.** Free, local, and it is easy to see why a passage was chosen.
The cost: a claim that shares no word with the source finds nothing.

**Local means local.** The API listens on 127.0.0.1 and refuses requests from
other origins and host names, because any website open in your browser could
otherwise send it requests. URL checks refuse private addresses, also after a
redirect. An uploaded file is deleted once its text is read. Runs do not store
the spec and code, so a code run opened from History has no "Copy fix prompt".
