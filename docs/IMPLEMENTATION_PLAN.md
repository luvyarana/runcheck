# RunCheck — Implementation Plan

**Project:** Agentic AI course project (proposal dated 2026-10-28).
**Team:** Luvya (agent core), Geetansh (sandbox and tools), Vikas (repair and verification), Ravi (evaluation and docs).
**Status:** Plan written 2026-12-03. Built the same day; see [TRACKER.md](TRACKER.md) for live status and [WALKTHROUGH.md](WALKTHROUGH.md) for what was run.

**Evidence labels**

| Label | Meaning |
|---|---|
| **[PROPOSAL]** | Stated in the approved proposal |
| **[VERIFIED]** | Checked by running it on this machine (Docker 29.9.2, `python:3.11-slim`) |
| **[DECISION]** | Design choice made in this plan, with the reason |
| **[ASSUME]** | Assumption, not yet checked |

---

## 1. What we must deliver

| # | Deliverable | Source | Where |
|---|---|---|---|
| D1 | Agent that takes a repo URL, follows the README in Docker, diagnoses, repairs, re-runs until a success check passes or it stops | [PROPOSAL] §1 | `runcheck/agent.py` |
| D2 | Output: corrected setup guide + patch for human review + run log tagging each fix verified/suggested | [PROPOSAL] §2 Report | `runcheck/report.py` |
| D3 | Three success checks: script exit 0 + expected output, web health request, test suite passes | [PROPOSAL] MVP | `runcheck/checks.py` |
| D4 | Decision branches: missing module, version conflict / wrong Python, missing file, secret needed, hang, same error / budget | [PROPOSAL] §2 table | `runcheck/diagnose.py`, `runcheck/repair.py` |
| D5 | Safety: no host mounts, cloned copy only, denylist (sudo, rm -rf, curl \| bash), timeouts, CPU/mem caps, step and time budget, README treated as untrusted | [PROPOSAL] §2 | `runcheck/sandbox.py`, `runcheck/llm.py` |
| D6 | Evaluation: 10 controlled-breakage repos (+ ~5 real classmate repos), two baselines (plain script, single-shot LLM guide) | [PROPOSAL] §1, §3 | `eval/` |
| D7 | Metrics: % broken repos verified-running, % unfixable repos correctly stopped, manual steps avoided per repo | [PROPOSAL] §1 | `eval/results/results.md` |
| D8 | Architecture diagram, README with setup/run, 3–5 page report, ethics and limitations, demo video | [PROPOSAL] §3 | `docs/` |

Automation level [PROPOSAL] §4: one required input (the URL), zero human steps during the run, one optional review of the patch. RunCheck never applies the patch to the real repo itself.

---

## 2. Architecture

```mermaid
flowchart LR
    URL[repo URL or path] --> Ingest
    Ingest[Ingest<br/>clone, list, read] --> Plan[Plan<br/>rules + optional LLM]
    Plan --> Exec[Execute step<br/>in container]
    Exec -->|ok| Next{more steps?}
    Next -->|yes| Exec
    Next -->|no| Verify[Verify<br/>success check]
    Exec -->|fail| Diag[Diagnose<br/>rule parser, LLM fallback]
    Verify -->|fail| Diag
    Diag --> Repair{untried fix?}
    Repair -->|yes| Apply[Apply fix<br/>pip / edit / switch image] --> Exec
    Repair -->|no, secret, GPU, budget| Stop[Stop + honest report]
    Verify -->|pass| Report[Report<br/>guide, patch, log]
    Stop --> Report
```

### Module map

| Module | Owner | Does |
|---|---|---|
| `runcheck/sandbox.py` | Geetansh | Starts a hardened container (`--cap-drop ALL`, `no-new-privileges`, `--cpus 1`, `--memory 1g`, `--pids-limit 256`, no volume mounts), copies the repo in with `docker cp`, runs commands under `timeout -s KILL`, denylist check before every command |
| `runcheck/tools.py` | Geetansh / Vikas | `clone_repo`, `list_files`, `read_file`, `pypi_info`, import→package map |
| `runcheck/readme.py` | Luvya | Rule-based planner: setup steps from README code blocks, Python version, repo type, success check |
| `runcheck/llm.py` | Luvya | Optional LLM planner and fallback classifier (Claude or Gemini). README wrapped as untrusted data; plan held to the README. Off when no API key |
| `runcheck/diagnose.py` | Luvya | Error text + exit code → one of the decision-branch kinds |
| `runcheck/repair.py` | Vikas | Kind → concrete fix (install, relax pin, rename path, switch Python image) or stop |
| `runcheck/checks.py` | Vikas | The three success checks |
| `runcheck/agent.py` | Luvya | The loop, budgets, per-run memory of attempted fixes |
| `runcheck/report.py` | Vikas | `report.md`, `runcheck.patch`, `runlog.json` |
| `runcheck/cli.py` | Vikas | `runcheck <url>` with a live step log |
| `eval/` | Ravi | Fault injector, cases, baselines, metrics |

### Key decisions

| Decision | Reason |
|---|---|
| The loop is plain code; the LLM only plans and classifies | Every action the agent can take is a fix we wrote and tested, so a confused model or an injected README cannot run arbitrary commands. [DECISION] |
| Works with no API key (rule mode) | Reproducible eval, free to run, and the LLM's value can be measured as an ablation. [DECISION] |
| Docker CLI via `subprocess`, no Python Docker SDK | No dependency for a handful of calls. [DECISION] |
| Health check uses `python -c urllib…` inside the container | `python:3.11-slim` has no curl. [VERIFIED] |
| Network stays on (pip needs PyPI) | A PyPI-only egress proxy is the upgrade path; noted as a limitation. [DECISION] |
| "Same error twice" = the error came back and no untried fix is left | A different fix for the same error is still worth one try; repeating one is not. [DECISION] |
| Default model `claude-opus-5-5`, override with `RUNCHECK_MODEL` | Current default model. [DECISION] |
| Gemini as a second provider (added 2026-12-03) | Free tier for students; newest stable flash model first, fall back on overload. [DECISION] |
| The LLM plan must come from the README (added 2026-12-03) | The eval caught the model weakening the success check and inventing steps. [VERIFIED] |

---

## 3. Milestones

| ID | Milestone | Owner | Done when |
|---|---|---|---|
| M0 | Repo, plan, tracker, walkthrough | all | This file exists |
| M1 | Sandbox + tools + denylist, unit tests | Geetansh | `pytest tests/test_sandbox.py` passes; container caps verified |
| M2 | README planner + diagnosis rules | Luvya | Unit tests per decision branch |
| M3 | Repairs + success checks + loop + report | Vikas, Luvya | One broken repo goes broken → verified end to end |
| M4 | Fault injector, 12 cases, both baselines | Ravi | `python -m eval.run_eval` writes results |
| M5 | Eval run, results, report, ethics | Ravi | `docs/REPORT.md` with real numbers |
| M6 | Human-only items: real classmate repos, user interviews, demo video | Ravi | See tracker |

---

## 4. Evaluation design

**Cases** (`eval/fault_injector.py` builds them from three clean templates: a script, a Flask app, a pytest library):

| Case | Fault | Expected |
|---|---|---|
| missing_dep | package dropped from requirements.txt | fix |
| import_alias | `import bs4` but package `beautifulsoup4` missing | fix (import map) |
| bad_pin | `requests==99.0.0` | fix (relax pin) |
| renamed_file | README runs `main.py`, file is `run.py` | fix (closest file) |
| wrong_req_name | README `pip install -r requirement.txt` | fix |
| conflict | `flask==3.0.0` with `werkzeug==2.0.0` | fix (relax conflicting pins) |
| wrong_python | uses `typing.override` (3.12+), README omits version | fix (switch image) |
| missing_test_tool | README says `pytest`, pytest not in requirements | fix |
| multi_fault | missing dep + renamed file | fix (two repairs) |
| needs_secret | reads `OPENAI_API_KEY` | stop, not attempted |
| needs_gpu | requires CUDA | stop |
| hang | run command never exits | stop at timeout |

**Baselines** [PROPOSAL]: (1) plain script — run README commands in order once, same success check; (2) single-shot LLM guide — one LLM call writes the setup commands, run once, same check (needs an API key; reported as skipped otherwise).

**Metrics**: verified-running rate on the 9 fixable cases; correct-stop rate on the 3 unfixable cases (stopped with the right reason, within budget); manual steps avoided = fixes the agent applied that ended verified.

---

## 5. Risks

| Risk | Mitigation |
|---|---|
| Controlled cases are easier than real repos | Ravi adds ~5 real classmate repos (M6); report says which numbers come from which set |
| Network is open inside the container | Caps dropped, no mounts, denylist; README is data; documented limitation |
| LLM suggests unsafe or wrong fixes | LLM can only pick a fix kind from our list; every command passes the denylist |
| Pip installs make eval slow | One shared base image, per-command timeout, small packages in templates |
