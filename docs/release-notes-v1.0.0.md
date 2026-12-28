# HalluCheck 1.0.0

HalluCheck finds hallucinations in AI-written Python code and documents, on
your own computer.

- **Code:** fabricated APIs, unrequested functions, and behaviour that differs
  from the spec. Test cases run in an isolated container.
- **Documents:** claims compared with a source, quoted passages that are
  verified to exist, and references looked up at Crossref and arXiv.
- **Three ways to use it:** web UI, command line, and a pull request check that
  needs no API key.
- **Your choice of model:** Gemini, Groq, or a local one through Ollama.

Start with `./start.sh`, or `pip install .` for the command line only.

Measured scores and their limits are in [evaluation.md](evaluation.md) and
[known-limits.md](known-limits.md).
