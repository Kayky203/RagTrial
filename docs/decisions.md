# Decisions

Short log: decision, why, alternative rejected. Newest at the bottom.

## Dataset tooling

### Dataset schema lives in `evals/dataset.py`, validated by pydantic
- **Why:** one model for the runner and the validator CLI; bad lines fail fast with line numbers.
- **Rejected:** a JSON Schema file for the dataset (second source of truth, weaker errors).

### `source` required for fact/synthesis, optional for no_answer
- **Why:** an unanswerable question has no source by definition; forcing one would be a fake value.
- **Rejected:** always-required `source` (would need a dummy file for no_answer cases).

### `must_include` checked deterministically before the judge
- **Why:** missing key facts/dates is a guaranteed correctness fail; no need to spend a judge call.
  Match is case-insensitive substring with normalized whitespace.
- **Rejected:** letting the judge catch it (slower, costs quota, nondeterministic);
  fuzzy/regex matching (more false passes, harder to reason about).

### Deterministic fail sets correctness=false, faithfulness/relevance=null
- **Why:** those criteria weren't evaluated; null excludes them from the pass rate instead of
  inventing a verdict.
- **Rejected:** marking all criteria failed (penalizes faithfulness for a correctness problem).

### `evals/` is a python package that adds `backend/` to `sys.path`
- **Why:** scripts run as `python -m evals.<x>` from the root and are importable from pytest,
  with no path hacks in each file.
- **Rejected:** putting eval code inside `backend/app` (user asked for `evals/`);
  making backend an installable package (extra build config for little gain).

## LLM-as-judge + runner

### Pass/fail per criterion instead of 1-5 scores
- **Why:** binary verdicts are more consistent across judge runs and aggregate into clear pass rates.
- **Rejected:** 1-5 Likert scores with a threshold (noisier, threshold is arbitrary).

### `refusal_ok` only for no_answer, forced to null in code otherwise
- **Why:** refusal only makes sense when the answer isn't in the sources; enforcing it in code
  doesn't depend on the model following instructions.
- **Rejected:** trusting the model's `refusal_ok` for every category.

### Rubric is the system prompt in `prompts/judge_vN.md`; case sent as a JSON user message
- **Why:** versioned rubric file (version stored in run config); JSON keeps case text clearly data,
  no template escaping, and a rubric change changes the cache key.
- **Rejected:** string-templating the case into the markdown (brace escaping, prompt injection).

### JSON mode + pydantic validation, one retry with error feedback
- **Why:** `response_mime_type=application/json` makes valid JSON likely; the retry prompt includes
  the error, which also bypasses the disk-cached invalid response.
- **Rejected:** retrying the identical prompt (would return the same cached bad output).

### Errored cases count as failures in pass rates
- **Why:** an eval must not look better when the pipeline crashes; `n_errors` is reported too.
- **Rejected:** excluding errored cases from the denominator (hides regressions).

### Results JSON + `index.json`, no database
- **Why:** files are enough for a handful of runs; the frontend reads `index.json` for the run list.
- **Rejected:** sqlite (project rule: no DB).

### TS types generated from the JSON Schema by `app/export_schema.py`
- **Why:** pydantic stays the single source of truth; a test fails if schema/types drift.
- **Rejected:** hand-written TS (drifts); json-schema-to-typescript (node dep for a small schema).

### `app/rag.py` is an interface stub for now
- **Why:** the runner calls `rag.answer` directly; the stub pins the contract (`RagResult`) before
  the pipeline exists.
- **Rejected:** going through the HTTP api (slower, needs a running server).
