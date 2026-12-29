# Known limits

## Results
- **An AI judgment can be wrong, in both directions.** See the error rates in
  [evaluation.md](evaluation.md). A test run or a lookup is more reliable.
- **The spec-deviation judgment is weak without test cases**, at least with the
  small local model. It often calls correct code wrong.
- **Gemini and Groq were not scored.** No key was available, so the measured
  LLM scores are for a small local model. Both clients are tested with fake
  replies only.
- **Our own labelled cases are few and self-made.** They catch regressions. They
  do not show how the checks do on your code.

## Code
- Python only, one file at a time.
- Library calls are checked against the installed version, on your operating
  system. A call into a library that is not installed is unverified; only the
  package name is checked, at PyPI.
- A package that exists on PyPI can still be the wrong one, or malicious.
- Calls on objects (`response.josn()`) are not checked, because their type is
  not known without running the code.
- Test cases need inputs and outputs that JSON can express. The sandbox has the
  standard library, numpy and requests. Code that needs anything else is judged
  by the model instead, and the result says so.
- The sandbox has no writable folder and no shared memory. Code that needs one,
  such as `multiprocessing` locks, fails its test cases there.
- The sandbox protects your computer, not the verdict: hostile code could fake
  its own test result inside the container.

## Documents
- Scanned PDFs are refused, because they have no text to read.
- With the small local model, most flags on real summaries were false alarms
  (RAGTruth). Read the evidence before you act on one.
- A sentence with two facts is one claim, and is supported only if both are.
- Text is split into sentences by rules. An unusual abbreviation, such as "D.C.",
  can cut a sentence in two.
- Passages are found by shared words. A claim that says the same in entirely
  different words can come out as unsupported.
- Evidence has page numbers for PDFs and line numbers for pasted text. Other files have neither.
- With no source, every claim is unverified. HalluCheck does not search the web.
- Crossref and arXiv do not know every publication. "Not found" is not proof
  that a reference is fake.
- A cited web page is checked for existence only, not for what it says.

## User interface
- Code runs opened from History have no fix prompt. The app does not store the
  spec and code.

## Installation
- `pip install .` adds modules with general names (`agents`, `api`, `services`).
  Use a separate virtual environment.
- `start.sh` needs Linux, macOS or WSL. It was only run on Linux.
