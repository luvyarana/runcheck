# RunCheck — Code audit (2026-12-03)

A whole-repo audit after the evaluation rounds. Assumed load: one person running the CLI, plus the evaluation script running repos one after another. Every finding was reproduced or confirmed by grep before it was fixed. All 13 are fixed, each in its own commit with a test where the logic is non-trivial.

## Must fix

| # | Finding | How we confirmed it | Fix | Commit |
|---|---|---|---|---|
| 1 | **A repo symlink could pull host files into the sandbox.** Copying followed symlinks, so `notes.txt -> ~/.ssh/id_rsa` would copy the real key into the container, where the repo's code has network access. | A test repo with a symlink to a fake secret: the container printed `FAKE-HOST-SECRET-123`. | Copy links as links; delete every link that points outside the repo right after cloning. | `fix(security): stop repo symlinks…` |
| 2 | **Non-UTF-8 output crashed the run.** Container output was decoded as strict UTF-8. | A script printing `caf\xe9` raised `UnicodeDecodeError`; no report was written. | `errors="replace"` when reading output. | `fix(sandbox): do not crash on non-UTF-8…` |
| 3 | **A malformed LLM reply crashed the run** (and the rest of an evaluation). | `"port": "8000 (default)"` raised `ValueError`. | Treat the reply as untrusted input; any wrong type or value falls back to the rule planner. | `fix(llm): fall back to rules when…` |

## Should fix

| # | Finding | How we confirmed it | Fix |
|---|---|---|---|
| 4 | Path correction used a plain text replace: fixing `main.py` → `run.py` turned `domain.py` into `dorun.py` in the patch. | Reproduced. | Replace whole names only. |
| 5 | "It outputs the PDF to `out/report.pdf`" made the path a required stdout string, so a working script stopped as OUTPUT_MISMATCH. | Reproduced. | Expected output only from explicit phrases ("should see", "expected output", "you will see", "it prints"). |
| 6 | `--check web` on a repo planned as a script kept `port=None`; the probe asked `127.0.0.1:None`. | Reproduced. | Work out the port from the command and its script. |
| 7 | A bad path, unsupported URL or stopped Docker printed a traceback and left the temp folder. | Reproduced. | Docker check up front; one-line errors with exit code 2; temp folder removed on failure. |
| 8 | The real-repo table said "Correct: no" for VERIFIED runs, because real repos have no known answer. | `eval/results_real/results.md`. | Score unknown cases as "-". |
| 9 | 144 committed report files contained the author's absolute home path. | grep. | Report local cases relative to the repo. |
| 10 | The loop's stop rules (same error after its fix, step budget) were only tested by the slow Docker evaluation. | No unit test failed when they broke. | Unit tests with a fake sandbox. |

## Nice to have

| # | Finding | Fix |
|---|---|---|
| 11 | `tools.pypi_versions` was never called. | Deleted. |
| 12 | The expected-output marker string was written in two files that had to change together. | One constant in `diagnose.py`. |
| 13 | Four import-map entries mapped a name to itself. | Deleted. |

## Not checked

The Claude provider live (no Anthropic key), Windows hosts, repos with more than 2,000 files (the file list stops there), and Docker on Linux hosts.
