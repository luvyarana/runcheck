# RunCheck — Tracker

Legend: ✅ done · 🟡 in progress · ⬜ not started · 👤 needs a human (cannot be done by the code) · ➖ dropped

Last updated: 2026-12-03

| ID | Task | Owner | Status | Evidence |
|---|---|---|---|---|
| M0.1 | Repo, plan, tracker, walkthrough | all | ✅ | `docs/` |
| M1.1 | Hardened container start / exec / stop | Geetansh | ✅ | `runcheck/sandbox.py` |
| M1.2 | Command denylist | Geetansh | ✅ | `sandbox.blocked`, 13 unit tests |
| M1.3 | clone_repo, list_files, read_file | Geetansh | ✅ | `runcheck/tools.py` |
| M1.4 | Sandbox tests on a live container | Geetansh | ✅ | `tests/test_docker.py::test_sandbox_limits` (caps 0, no mounts, 1 GiB cap, timeout kill, sudo denied) |
| M2.1 | README planner (steps, Python version, check) | Luvya | ✅ | `runcheck/readme.py`, 3 unit tests |
| M2.2 | Error classifier (all decision branches) | Luvya | ✅ | `runcheck/diagnose.py`, 10 unit tests |
| M2.3 | Optional LLM planner / classifier | Luvya | ✅ | `runcheck/llm.py`: Claude or Gemini; plan held to the README; run live with Gemini |
| M3.1 | Repairs: install, import map, relax pin, closest file, switch image, import path | Vikas | ✅ | `runcheck/repair.py`, 6 unit tests |
| M3.2 | PyPI lookup | Vikas | ✅ | `tools.pypi_info` |
| M3.3 | Three success checks | Vikas | ✅ | `runcheck/checks.py`; all three verified in eval |
| M3.4 | Agent loop with budgets and fix memory | Luvya | ✅ | `runcheck/agent.py` |
| M3.5 | Report: guide, patch, run log | Vikas | ✅ | `runcheck/report.py`; sample in `eval/results/reports/` |
| M3.6 | CLI with live step log | Vikas | ✅ | `runcheck` command |
| M4.1 | Fault injector + 17 cases | Ravi | ✅ | `eval/fault_injector.py` (11 fixable, 3 unfixable, 3 clean) |
| M4.2 | Baseline 1: plain script | Ravi | ✅ | `repair_enabled=False` |
| M4.3 | Baseline 2: single-shot LLM | Ravi | ✅ | `llm_once` with Gemini: 1/11 broken repos |
| M5.1 | Eval run + results | Ravi | ✅ | `eval/results/results.md`: runcheck 11/11, runcheck+llm 11/11, llm_once 1/11, plain 0/11 |
| M5.2 | Report, ethics, limitations | Ravi | ✅ | `docs/TECHNICAL_REPORT.md` |
| M5.3 | Architecture diagram, README | Luvya / Vikas | ✅ | `README.md`, `docs/IMPLEMENTATION_PLAN.md` §2 |
| M6.1 | 5 real classmate repos | Ravi | ✅ | `eval/results_real/`: 2 verified, 3 correct stops; 3 RunCheck bugs found and fixed |
| M6.2 | User interviews | Ravi | ➖ | Dropped by the team (2026-12-03) |
| M6.3 | Demo video | Ravi | ✅ | `docs/RunCheck_demo.mp4`: full-screen recording of `./demo.sh`, 2 min 20 s |
| M6.4 | LLM ablation (`llm_once`, `runcheck+llm`) | Luvya | ✅ | Gemini (`gemini-3.5-flash-lite`); 3 LLM failure modes found and fixed (REPORT §3.5) |
| M7.1 | Whole-repo code audit and fixes | all | ✅ | `docs/AUDIT.md`: 13 findings, all fixed with tests |
| M7.2 | Report within the 3-5 page limit, PDF | Ravi | ✅ | `docs/TECHNICAL_REPORT.pdf` (5 pages, A4) |
| M8.1 | 3-page submission report with the course's 7 sections + architecture diagram | Ravi / Luvya | ✅ | `docs/REPORT.pdf` (3 pages), `docs/architecture.svg` |
| M8.2 | Demo script and submission ZIP builder | Luvya | ✅ | `demo.sh`, `make_submission.sh` |
| M7.3 | Remove the author's home path from git history | Luvya | ✅ | History rewritten and force-pushed; 0 matches in any commit |

## Change log

- 2026-12-03 — Plan, tracker and walkthrough created. Docker 29.9.2 started; `python:3.11-slim` pulled; pip verified working under `--cap-drop ALL --security-opt no-new-privileges`.
- 2026-12-03 — Built sandbox, tools, planner, classifier, repairs, checks, loop, report, CLI. First end-to-end run: `multi_fault` verified with 2 fixes in 5.6 s.
- 2026-12-03 — Eval v1 (14 cases): 8/10 broken repos verified. Both misses traced to our pytest template (no `conftest.py`). Fixed the template, added `local_import` repair (`python -m pytest` / `PYTHONPATH=.`) and its own case, added clean controls for web and tests.
- 2026-12-03 — Eval v2 (17 cases): runcheck 11/11 verified, 3/3 correct stops, 3/3 clean with no false fixes; plain baseline 0/11. 36/36 tests pass.
- 2026-12-03 — Real repos: ran all 5 in-scope public Python repos of a classmate (geetxnshgoyal). v1 crashed on a UTF-16 requirements.txt and mis-read two READMEs. Fixed: UTF-16 reading, fence-agnostic README fallback, Django runserver, `VAR=value` command prefixes, namespace imports (`google.cloud.*`), new stops for author-machine paths, interactive prompts and GCP credentials. Final: 2 verified, 3 correct stops. Controlled eval re-run with final code: unchanged (11/11, 3/3, 3/3). 41/41 tests pass. Demo video dropped; interview guide added.
- 2026-12-03 — LLM round: added Gemini provider (Google AI Studio key). Fixed a closed-client bug and added a model fallback chain (newer flash models were overloaded; calls answered by gemini-3.5-flash-lite). The LLM runs exposed three failure modes, each fixed with a test: the model weakened the success check (2 false VERIFIED on real repos), invented a `pip install -e .` step, and ran the server as a setup step. Rule: the LLM plan must come from the README. Final: runcheck+llm 11/11, 3/3, 3/3 (same as rules); llm_once 1/11; real repos identical across RunCheck modes, no false successes. 48/48 tests pass.
- 2026-12-03 — Code audit: 13 findings, all reproduced and fixed in separate commits with tests. Must-fix: repo symlinks could pull host files into the sandbox; non-UTF-8 output crashed runs; malformed LLM replies crashed runs. Also: whole-name path correction, stricter expected-output phrases, port for `--check web`, one-line CLI errors and temp cleanup, real-repo scoring '-', no home paths in reports, agent loop unit tests, dead code removed. 62/62 tests pass. Evaluation re-run.
- 2026-12-03 — Removed the author's home path from all 48 commits (history rewritten, force-pushed; teammates must re-clone). Report trimmed from 6 to 5 printed pages (proposal limit 3-5) with no result changes; added `docs/REPORT.pdf`. Only the user interviews (M6.2, a human task) remain.
- 2026-12-03 — User interviews dropped from scope; interview guide removed. Every remaining task is done.
- 2026-12-03 — Course brief arrived: ZIP with demo video, source, and a 2-3 page report with 7 named sections. Wrote a new 3-page `docs/REPORT.md` with an architecture diagram; the long report became `docs/TECHNICAL_REPORT.md`. Added `demo.sh` (records in about 1 minute) and `make_submission.sh`. Demo video is required again; only recording it remains.
- 2026-12-03 — Demo video recorded (full screen, live run of `demo.sh`) and added as `docs/RunCheck_demo.mp4`. Every deliverable in the course brief is done.
