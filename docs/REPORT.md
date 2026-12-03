# RunCheck — Project Report

**Team Avengers Doomsday:** Luvya, Geetansh, Vikas, Ravi · **Date:** 2026-12-03 · **Code:** [github.com/luvyarana/runcheck](https://github.com/luvyarana/runcheck)

## 1. Problem Statement

Student repos often fail on a clean machine. The README forgets a package, omits the Python version, or points at a file that was renamed. The author loses hours, or submits a project that does not run. Our course requires a repo that runs from its README on a clean setup.

**RunCheck** is an agent that takes a GitHub URL or folder and follows the README inside a disposable Docker container. It diagnoses each failure from the container's output, repairs it and re-runs until a defined success check passes. If it cannot get there, it stops and says why. It never touches the real repo. It outputs a corrected setup guide, a patch for a human to review and a run log.

## 2. Architecture Diagram

![RunCheck architecture](architecture.svg)

- **Plan:** a rule planner reads the README's shell commands and picks a success check. An optional LLM planner (Gemini or Claude) returns the same structure, but every step and the check must appear in the README.
- **Loop:** each failure is classified into one of 16 kinds by regex rules. Fixable kinds get candidate repairs, best first. The agent remembers every fix it tried, so it never repeats one.
- **The loop is code, not a free-running LLM:** the actions are few and known, so they are tested and reproducible, and a prompt-injected README cannot run arbitrary commands.

## 3. Guardrails and Evaluations

| Guardrail | How it works |
|---|---|
| Isolation | Container with `--cap-drop ALL`, `no-new-privileges`, no volume mounts; the repo is copied in. Symlinks pointing outside the repo are deleted, so host files (e.g. SSH keys) cannot leak in |
| Resources | 1 CPU, 1 GB RAM, 256 processes; per-command `timeout -s KILL`; budgets of 30 commands and 20 minutes |
| Command denylist | `sudo`, destructive `rm -rf`, `curl … \| sh`, `mkfs`/`dd`, fork bombs, nested `docker` |
| Honest success | "VERIFIED" only after a concrete check passes: the script prints the expected output, the server answers HTTP, or the tests pass. The LLM can never define or weaken the check |
| Untrusted input | README and output are treated as data. A malformed LLM reply falls back to the rule planner |
| Secrets | A repo that needs an API key is reported, never attempted. RunCheck never asks for or stores keys |

**Edge cases, exceptions and failure scenarios:**

| Situation | What RunCheck does |
|---|---|
| Missing package, wrong import name (`cv2`, `yaml`), version that doesn't exist, conflicting pins, wrong Python, renamed file, missing pytest | Repairs it, re-runs, keeps the fix only if the check passes |
| Needs an API key, a GPU, a dataset on the author's machine, or a keyboard login | Stops with that reason |
| Command hangs or runs out of memory | Killed at the timeout or memory cap; stops with the reason |
| Same error returns after every fix, or a budget runs out | Stops; the error is never retried in a loop |
| Tests fail on real assertions | Reported as a code problem; source code is never edited |
| Non-UTF-8 output, UTF-16 files, bad path, Docker not running | Handled; one-line error and exit code 2 instead of a crash |

## 4. Test Set Coverage

The **controlled test set** has 17 repos built by `eval/fault_injector.py` from three working templates: a script with an expected output, a Flask web app and a pytest package. It covers all three success checks and every decision branch.

| Group | Cases | Scenarios |
|---|---|---|
| Broken, fixable | 11 | missing dependency; import name ≠ package name; pin that doesn't exist; renamed entry file; typo in requirements file name; two faults at once; conflicting pins; README never installs requirements; needs Python 3.12; pytest not installed; pytest cannot import the package |
| Unfixable (failure cases) | 3 | needs an API key; needs a CUDA GPU; never exits |
| Clean controls (edge cases) | 3 | one per template, nothing broken; catches an agent that "fixes" working code |

**Real repos:** 5 public Python repos by a classmate (`geetxnshgoyal`), unchanged. **Unit tests:** 60 fast tests plus 2 on a live container (62 pass).

## 5. Evaluation Metrics

**Verified-running rate** (broken repos where the check passed), **correct-stop rate** (unfixable repos stopped with the right reason, no looping), **false-fix rate** (clean repos changed; must be 0), **manual steps avoided** (fixes in verified runs) and **time per repo**. We compare four systems: **plain** (runs the README once, no repair), **llm_once** (one LLM call writes the setup plan, no repair), **runcheck** (our agent, rules only) and **runcheck+llm** (our agent with Gemini).

## 6. Evaluation Results

**Controlled test set** (17 repos, a fresh container each, 60 s per-command timeout):

| System | Broken repos verified | Unfixable stopped correctly | Clean, no false fixes | Manual steps avoided | Mean time |
|---|---|---|---|---|---|
| plain | 0/11 (0%) | 3/3* | 3/3 | 0 | 5.0 s |
| llm_once (Gemini) | 1/11 (9%) | 3/3* | 3/3 | 0 | 14.9 s |
| **runcheck** | **11/11 (100%)** | **3/3** | **3/3** | **12** | 5.8 s |
| runcheck+llm (Gemini) | 11/11 (100%) | 3/3 | 3/3 | 11 | 15.9 s |

\* The baselines "stop" only because they never retry, and they give no reason. RunCheck names it: "requires a secret (OPENAI_API_KEY)", "requires a GPU", "did not finish within the timeout".

**Real repos:** `django-crm` and `cyber-incident` were verified (both servers answer HTTP). `spook` (needs GCP credentials), `uidai` (reads data from the author's own folder) and `Instagram-CLI-python` (waits for a keyboard login) were stopped with the correct reason. The plain baseline stopped too, but with a wrong reason or none.

**What we learned:**
- 100% on the controlled set is the expected ceiling, since we designed those faults.
- The real repos found 3 bugs that the controlled set missed (a UTF-16 requirements file, a README inside a code fence, `VAR=value` command prefixes). A code audit found 13 more, including the symlink leak. All are fixed with tests.
- With Gemini planning, the model twice weakened the success check (2 false VERIFIED results), invented a setup step, and ran the server as a setup step. We now enforce that the README is the specification. Since then there have been no false successes.

## 7. Team Contributions

| Member | Responsibility | Delivered |
|---|---|---|
| Luvya | Agent core | Agent loop with budgets and fix memory, README planner, error classifier, LLM layer (Gemini/Claude), architecture |
| Geetansh | Sandbox and tools | Hardened Docker sandbox, command denylist, repo cloning and file tools, live-container tests |
| Vikas | Repair and verification | Repair actions, PyPI lookup, import-to-package map, the three success checks, CLI and report output, README |
| Ravi | Evaluation and docs | Fault injector and 17-case test set, baselines, evaluation runs on controlled and real repos, report |

Further detail: `docs/TECHNICAL_REPORT.md` (design, ethics, limitations) and `docs/AUDIT.md` (code audit).
