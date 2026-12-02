# RunCheck — Walkthrough

A running log of what was built and what was actually run, newest part at the bottom. Each part says what changed, the commands, and the real output.

---

## Part 0 — Setup (2026-12-03)

- Created `runcheck/` with `git init`, and `docs/IMPLEMENTATION_PLAN.md`, `docs/TRACKER.md`, this file.
- Started Docker Desktop (server 29.9.2) and pulled `python:3.11-slim`.
- Verified the sandbox flags do not break pip:

```bash
docker run --rm --cpus 1 --memory 1g --pids-limit 256 --cap-drop ALL \
  --security-opt no-new-privileges python:3.11-slim \
  bash -c 'pip install -q pyyaml && python -c "import yaml;print(yaml.__version__)"; which timeout curl'
```

Output: `6.0.4`, `/usr/bin/timeout`, and no curl. So the per-command timeout uses coreutils `timeout`, and the web health check uses Python's `urllib` inside the container.

---

## Part 1 — Sandbox, planner, classifier, repairs, loop (2026-12-03)

Built the whole pipeline in `runcheck/`:

| File | What it does |
|---|---|
| `sandbox.py` | Hardened container (`--cap-drop ALL`, `no-new-privileges`, `--init`, 1 CPU, 1 GiB, 256 pids, no mounts). Repo copied in with `docker cp`. Each command runs under `timeout -s KILL` after the denylist check. A web server runs in its own process group so it can be killed cleanly |
| `tools.py` | Clone (public https Git URLs or local dirs only), list/read files (no path escape), PyPI lookup, 40-entry import→package map |
| `readme.py` | Finds shell commands in fenced and inline code, drops clone/venv lines, folds `cd`/`export` into later commands, finds Python version and expected output, picks script / web / tests check |
| `diagnose.py` | One regex rule per decision branch; stdlib-API errors mean wrong Python |
| `repair.py` | Candidate fixes per diagnosis, best first |
| `checks.py` | The three success checks; web probe uses Python `urllib` (no curl in slim) and stops early if the server process dies |
| `agent.py` | The loop: budgets, memory of tried fixes, stop reasons, Python switch restarts the plan |
| `report.py` | `report.md`, `runcheck.patch`, `runlog.json` |
| `llm.py` | Optional Claude planner/classifier, README wrapped as untrusted data |

First end-to-end run on the multi-fault case (missing dependency + renamed entry file):

```bash
runcheck eval/cases/multi_fault
```

```
[plan:rules] Python 3.11, 1 setup step(s), script check: python main.py
  ✓ step 1: pip install -r requirements.txt
  ✗ check: python main.py  [exit 2] -> MISSING_FILE main.py
  ↻ fix: `main.py` does not exist; closest file is `run.py`
  ✗ check: python run.py  [exit 1] -> MISSING_MODULE tabulate
  ↻ fix: Install missing package `tabulate` and add it to requirements.txt
  ✓ check: python run.py

VERIFIED: script check passed  (2 fix(es), 5.6s)
```

The patch it wrote corrects the README (`python main.py` → `python run.py`) and adds `tabulate` to `requirements.txt`.

## Part 2 — Tests (2026-12-03)

```bash
pytest
```

`36 passed in 8.56s`. That is 34 host-only unit tests (denylist, every diagnosis branch, planner, repairs, clone/read safety) and 2 Docker tests.

The live sandbox test caught a bug in the test itself: the overlay root filesystem's `workdir=…/work` option matched a substring check for `/work`. The test now checks mount points, not raw text.

## Part 3 — Evaluation v1 → v2 (2026-12-03)

**v1** (14 cases): RunCheck verified 8/10 broken repos. Both misses (`wrong_python`, `missing_test_tool`) stopped on `No module named 'mathlib'`. The cause was our pytest template: no `conftest.py`, so pytest could not import the local package even when nothing else was broken. RunCheck refused to pip-install a local module, which was the right call.

Changes:
1. Template gets a root `conftest.py`, so every case tests only its injected fault.
2. New repair: a local module that cannot be imported gets `python -m pytest` (tests) or `PYTHONPATH=.` (scripts).
3. New cases: `local_import`, `clean_web`, `clean_tests`.

**v2** (17 cases):

```bash
python -m eval.run_eval
```

| System | Broken repos verified | Unfixable stopped correctly | Clean, no false fixes | Fixes applied | Mean time |
|---|---|---|---|---|---|
| plain | 0/11 | 3/3 (trivially: never retries) | 3/3 | 0 | 5.0 s |
| runcheck | 11/11 | 3/3 | 3/3 | 12 | 5.8 s |

The LLM systems were skipped (no `ANTHROPIC_API_KEY`). Per-case reports for every run are in `eval/results/reports/<system>/<case>/report.md`; the full log is `eval/eval_run.log`.

**Next:** real classmate repos (`--repos`), LLM ablation once a key is set, user interviews, demo video. See the tracker.

## Part 4 — Real repos (2026-12-03)

Ran RunCheck on the five public repos of our teammate Geetansh (`geetxnshgoyal`) that fit the scope: `uidai`, `django-crm`, `cyber-incident`, `Instagram-CLI-python`, `spook`.

```bash
python -m eval.run_eval --cases clean_script --systems plain,runcheck --timeout 180 \
  --out eval/results_real --repos https://github.com/geetxnshgoyal/uidai,https://github.com/geetxnshgoyal/django-crm,...
```

**v1** found three RunCheck bugs:

| Repo | What went wrong | Fix |
|---|---|---|
| django-crm | `UnicodeDecodeError`: requirements.txt is UTF-16 (PowerShell `pip freeze >`) | `tools.read_text` detects UTF-16 BOMs; used everywhere files are read |
| django-crm | README wrapped in ```` ```markdown ````, so no commands were found; `runserver` not seen as a server | Fall back to a line-by-line scan when fences yield no run command; `manage.py runserver` → web check on 0.0.0.0:8000; skip the interactive `createsuperuser` |
| cyber-incident | `PYTHONPATH=. uvicorn …` dropped; the "prefer server" rule matched `uvicorn` inside a `pip install` line | `readme.head()` skips leading `VAR=value`; only run commands can be the server |
| spook | Installed the unrelated `google` package for `from google.cloud import firestore` | Read the full import from the traceback; `google.cloud.X` → `google-cloud-X` |
| uidai, Instagram | Stopped with a vague reason | New stops: `HARDCODED_PATH` (author's `/Users/…`), `NEEDS_INPUT` (`EOFError` on a prompt), GCP `DefaultCredentialsError` → secret |

**Final:**

| Repo | RunCheck |
|---|---|
| django-crm | VERIFIED: web check on :8000 |
| cyber-incident | VERIFIED: web check on :8000 |
| spook | STOPPED: installed `google-cloud-firestore`, then needs GCP credentials |
| uidai | STOPPED: reads `/Users/geetanshgoyal/Downloads/…`, data not in repo |
| Instagram-CLI-python | STOPPED: waits for keyboard login |

The eval runner was overwriting `eval/results/` on every run, so it now takes `--out`. The controlled eval was re-run with the final code: still 11/11 verified, 3/3 correct stops, 3/3 clean. `pytest`: 41 passed.
