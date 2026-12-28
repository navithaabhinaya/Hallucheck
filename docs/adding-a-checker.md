# Add a checker

Example: a check called `naming` in the code pipeline.

1. **Write the check** in `agents/naming_checker.py`. Return dataclasses with a
   verdict, a reason and a line. Use three verdicts: good, bad, and "could not
   tell". Prefer code over a model. If you need the model, call
   `services.llm.ask_json`, which handles retries, caching and call counting,
   and catch `LLMError` as "could not tell".

2. **Add it to the graph** in `agents/orchestrator.py`: a node wrapped in
   `traced`, its result and error in `PipelineState`, and its name in `CHECKS`.
   `traced` makes it show up in the Agent Trace.

3. **Convert its result** in `from_code` and `errors` in
   `services/findings.py`. This is all the CLI and the API need.

4. **Offer it**: add the name to `CodeCheckName` in `api/schemas.py`, and to
   `CodeCheck` in `frontend/src/api.ts`, `CHECKS` in `frontend/src/labels.ts`
   and `MODE_CHECKS` in `frontend/src/pages/Verify.tsx`.

5. **Measure it.** Add at least 30 labelled cases in `eval/golden_set_naming.py`,
   with good code as well as bad, and mark a part of them `held_out`. Copy the
   shape of `eval/scorer_scope_creep.py`. If the check needs no model, add it to
   the fast part of `eval/regression_gate.py`.

6. **Test it** with the fake model in `tests/conftest.py`: one good case, one
   bad case, and the model being unreachable.

If you change a prompt, raise `PROMPT_VERSION` in `config.py`. Cached answers
and saved benchmark progress are tied to it.
