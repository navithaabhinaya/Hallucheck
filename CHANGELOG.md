# Changelog

## 1.0.0

### Added
- Web UI for code and documents, with history, agent trace, evaluations and settings
- Claims check: compares AI-written text with a PDF, DOCX, TXT or MD source, or with pasted text
- Citations check: DOIs, arXiv IDs, URLs and titled references
- "Copy fix prompt" button that turns the findings into a prompt, without a model
- Local API with background runs and partial results
- Sandbox that runs test cases in a container without network access
- Groq and Ollama as alternatives to Gemini
- `hallucheck` command with `claims`, `citations`, `doctor` and `build-sandbox`
- `start.sh`, a lock file and a sample workflow that checks pull requests
- Benchmarks on public datasets, and an evaluation report

### Fixed
- Standard library modules and packages like `cv2` and `yaml` were called fabricated
- Aliases (`np.make_magic`) and `from` imports were not checked
- Variables named like a module were mistaken for it
- `get` counted as requested because the spec contained "target"
- `async def` functions were skipped
- Code with a syntax error passed
- The exit code ignored scope creep and checker errors

### Changed
- Submitted code no longer runs inside the HalluCheck process
- Golden sets grew to at least 30 cases per code check, with a held-out part
- Scores report precision, recall and F1, not only accuracy
