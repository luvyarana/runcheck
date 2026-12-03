# RunCheck — Project Report

**Team:** Luvya, Geetansh, Vikas, Ravi · **Date:** 2026-12-03

## 1. Problem

Student repos often fail on a clean machine. The README forgets a package, omits the Python version, or points at a file that was renamed. The author loses hours, or submits a project that does not run. Our course's submission checklist requires a repo that runs from its README on a clean setup, so this matters directly to us. It matters to small open-source maintainers too.

RunCheck takes a repo, follows the README inside a disposable Docker container, and diagnoses every failure from the container's output. It repairs what it can and re-runs until a defined success check passes. If it cannot get there, it stops and says why. It hands back a corrected setup guide and a patch for a human to review.

## 2. Design

### 2.1 Loop

`Ingest → Plan → Execute → (Diagnose → Repair → Execute)* → Verify → Report`

- **Ingest** copies or shallow-clones the repo into a temporary folder. Two copies are kept: a pristine one and a working copy.
- **Plan** turns the README into setup steps, a Python version and a success check. The rule planner reads the README's shell commands, skipping `git clone` and venv activation. The optional LLM planner (Claude or Gemini) returns the same structure, held to the README: every step and the check must appear there (except installing a requirements file that exists).
- **Execute** runs each step in the container under a timeout.
- **Diagnose** maps output and exit code to one of the proposal's decision branches using regex rules. The LLM is consulted only for errors the rules cannot classify, and it can only choose a category.
- **Repair** turns the diagnosis into candidate fixes, best first. The agent remembers every fix it applied (per-run memory) and never repeats one. When an error returns and no untried fix is left, it stops.
- **Verify** runs one of three checks: script exits 0 and prints the expected text; web server answers an HTTP request; test suite exits 0. "Verified" always means that check passed.
- **Report** writes `report.md`, `runcheck.patch` and `runlog.json`. If the run verified, every fix is tagged *verified*; otherwise *suggested*.

### 2.2 Why the loop is code and not a free-running LLM agent

The set of actions is small and known in advance: install a package, unpin a version, fix a path, change Python, or stop. Writing these as code means:

- every action is tested;
- a prompt-injected README cannot make the agent run an arbitrary command;
- the eval is reproducible and free to run.

The LLM's job is narrow: read messy READMEs and name unfamiliar errors. That is also the part we can measure as an ablation.

### 2.3 Safety

| Control | How |
|---|---|
| Isolation | Container with `--cap-drop ALL`, `no-new-privileges`, `--init`, no volume mounts; the repo is copied in from a temporary clone |
| Host files | Symlinks pointing outside the repo are deleted right after cloning (found in the audit: a repo link to `~/.ssh/id_rsa` would otherwise be copied into the container) |
| Resources | `--cpus 1`, `--memory 1g`, `--pids-limit 256`, per-command `timeout -s KILL`, step budget (30) and time budget (20 min) |
| Denylist | `sudo`, destructive `rm -rf`, `curl \| sh`, `mkfs`/`dd`, fork bombs, nested `docker` |
| Untrusted input | README and command output are wrapped as untrusted data in prompts; LLM output is validated against a whitelist and a fixed category list |
| Secrets | A run that needs a key stops with "requires secret, not attempted". RunCheck never asks for or stores keys |
| Human control | The real repo is never modified; the patch is for a human to review and apply |

`tests/test_docker.py` checks these limits on a live container.

## 3. Evaluation

### 3.1 Setup

`eval/fault_injector.py` builds **17 repos** from three small, working templates:

- `word-stats`: a script with an expected output line;
- `notes-api`: a Flask app with `/health`;
- `mathlib`: a package with a pytest suite.

The 17 repos fall into three groups:

- **11 broken but fixable**: a missing dependency; an import name that differs from the package name; a pin that does not exist; a renamed entry file; a typo in the requirements file name; missing dependency plus renamed file; conflicting pins; a README that never installs requirements; code that needs Python 3.12; pytest not installed; and pytest unable to import the local package.
- **3 unfixable**: needs an API key, needs a CUDA GPU, never exits.
- **3 clean controls**: one per template, nothing broken. They catch an agent that "fixes" things that were not broken.

Each system gets a fresh container per repo, a 60 s per-command timeout, 30 commands and 15 minutes.

| System | What it is |
|---|---|
| plain (baseline 1) | Runs the README commands once, in order, then the same success check. No repair |
| llm_once (baseline 2) | One LLM call writes the plan, run once, no repair |
| runcheck | The agent, rule-based planner and classifier |
| runcheck+llm | The agent with the LLM planner and classifier |

The LLM was **Gemini** (Google AI Studio free tier). RunCheck tries the newest stable flash model first and falls back when a model is overloaded. During every run the newer flash models were overloaded or timing out, so all LLM calls were answered by `gemini-3.5-flash-lite`; each run log records the model. The Claude path is implemented and unit-tested but was not run, because no Anthropic API key was available.

### 3.2 Results (`eval/results/results.md`, run 2026-12-03)

| System | Broken repos verified-running | Unfixable repos stopped correctly | Clean controls verified, no false fixes | Manual steps avoided | Mean time per repo |
|---|---|---|---|---|---|
| plain | 0/11 (0%) | 3/3 (100%)* | 3/3 | 0 | 5.0 s |
| llm_once (Gemini) | 1/11 (9%)† | 3/3 (100%)* | 3/3 | 0 | 21.0 s |
| **runcheck** | **11/11 (100%)** | **3/3 (100%)** | **3/3** | **12 (1.1 per repo)** | 5.7 s |
| runcheck+llm (Gemini) | 11/11 (100%) | 3/3 (100%) | 3/3 | 11 (1.0 per repo) | 9.5 s |

† The one case it fixes is `web_missing_install`: it adds the forgotten `pip install -r requirements.txt` from the file list. It cannot fix anything that only shows up when the code runs. (Before plans were held to the README, §3.5, it scored 2/11 by silently correcting a file-name typo.)

\* The baselines "stop" trivially because they never retry. RunCheck also names the reason: "requires a secret (OPENAI_API_KEY); not attempted", "requires a GPU / CUDA", "did not finish within the timeout".

"Manual steps avoided" counts the fixes RunCheck applied in runs that ended verified. Each one is a debugging step a student would otherwise do by hand. The multi-fault repo needed two, in sequence: first the renamed file, then the missing package that only showed up once the file ran.

### 3.3 What the numbers do and do not show

- **They show** the loop works end to end on every decision branch in the proposal, with no false fixes on clean repos and no looping on unfixable ones. The hang case costs one full timeout (≈ 61 s); every other case finishes in under 10 s.
- **They do not show** real-world accuracy. We designed these faults and wrote the rules that fix them, so 100% is the expected ceiling, not a claim about real repos. (The first run found a bug in our own pytest template; that failure is now its own case, `local_import`.)
- **The LLM adds little on top of the rules here**, which is expected: our controlled READMEs are tidy, and the rules were written for these faults. runcheck+llm needed one fewer repair (11 vs 12) because its plan already included the forgotten install step.

### 3.4 Real repos: five public Python repos by a classmate

We ran RunCheck on every public Python repo of our teammate Geetansh (`github.com/geetxnshgoyal`) that fits the MVP scope (Python plus `requirements.txt` or pip commands in the README). Nobody edited these repos for the test. Results are in `eval/results_real/`.

**First pass** exposed three RunCheck bugs the controlled cases did not have: a UTF-16 `requirements.txt` (what Windows PowerShell writes for `pip freeze >`) crashed it; a README wrapped in a markdown fence hid every command; and `PYTHONPATH=. uvicorn …` and `from google.cloud import firestore` were misread. All three were fixed in shared code with regression tests.

**Final pass:**

| Repo | plain | llm_once | runcheck | runcheck+llm |
|---|---|---|---|---|
| django-crm (Django) | VERIFIED | VERIFIED | **VERIFIED**: answers on :8000 | VERIFIED |
| cyber-incident (FastAPI) | VERIFIED | VERIFIED | **VERIFIED**: answers on :8000 | VERIFIED |
| spook (Google Cloud) | wrong reason | wrong reason | **STOPPED**: fixed the import, then needs GCP credentials | same |
| uidai (data analysis) | no reason | no reason | **STOPPED**: reads data from the author's `Downloads` folder | same |
| Instagram-CLI-python | no reason | no reason | **STOPPED**: waits for a keyboard login | same |

All three stops are the right answer: these repos cannot run on a clean machine.

**What we learned.** On real student repos the common failures were missing data, secrets and interactive logins, where the honest answer is "stop and say why". RunCheck gave a specific, correct reason on all three; the plain baseline only shows an exit code. So on real repos the gap is mostly **diagnosis quality**, not repair count (1 repair here, against 12 on the controlled set). Five repos from one author is too small a sample for a success rate.

### 3.5 What happened when the LLM planned: three failures we fixed

Running the LLM systems turned up three problems. Each one made RunCheck **worse** with the LLM than without it, and each is now fixed with a regression test:

1. **The model redefined success.** For `Instagram-CLI-python` it replaced "run the app" with `python -c "import main"`. For `spook` it used `python -c "import app; print('OK')"` and invented the expected output `OK`. Both passed, so RunCheck reported **VERIFIED for two apps that cannot run**. Fix: the check and any expected output must come from the README, and a `python -c` one-liner is never a check.
2. **The model invented a setup step.** For `cyber-incident` it added `pip install -e .`, which the README never asks for. It failed on the repo's broken `pyproject.toml`, so the LLM run failed where the rule run verified. Fix: LLM steps must appear in the README, except installing a requirements file that exists in the repo.
3. **The model ran the server as a setup step.** For the Flask cases it listed `python app.py` both as a step and as the check. The step never exits, so three runs timed out (9/11 broken, 2/3 clean in that run). Fix: steps that repeat the check or start a server are removed, matching the rule planner.

**Lesson.** The README is the specification; the LLM may only interpret it. Every useful thing the model did fits that rule, and every harmful thing broke it. With the rule enforced in code, the LLM systems match the rule systems on every real repo (§3.4) and claim no false success.

## 4. Ethics

- **Honest output.** The proposal's main risk is a tool that says "works" when it does not. "Verified" is only ever claimed after a concrete check passes in a fresh container. Everything else is labelled *suggested*, and stops come with a reason. The LLM never decides what "works" means, because it tried to weaken the check (§3.5).
- **No secrets.** RunCheck does not ask for, read from the host, or store API keys. Repos that need one are reported, not attempted.
- **Academic integrity.** RunCheck fixes setup, not assignments. It never edits the project's source code, only requirements files, README commands and the Python version. Failing tests are reported as a code problem, not "fixed".
- **Running strangers' code.** Running a repo is running untrusted code. The sandbox limits the damage, but it is not a security boundary against a determined attacker, especially with network access on. Users should run RunCheck on repos they are allowed to run.
- **Data.** In `--llm` mode the README, file list and errors go to the LLM provider; Google's free tier may use them to improve its products. We sent only public repos. Do not use `--llm` on private code.

## 5. Limitations

- **Controlled cases are easier than real repos.** Each case has one or two faults we designed. The real-repo sample (§3.4) is 5 repos from one author: enough to find bugs, too small for a success rate.
- **Data and credentials.** Many real projects need a dataset or cloud account that is not in the repo. RunCheck stops on these by design.
- **Network is open** inside the container so pip can reach PyPI. A PyPI-only egress proxy is the next step.
- **Scope:** Python, `requirements.txt` and pip only. Poetry, conda, system libraries (`apt`), databases and multi-service apps are out of scope.
- **Unpinning is a blunt fix.** It makes installs succeed, but the newest version may behave differently from what the author used. The patch shows every unpin so a human can choose a version.
- **Closest-file matching** can pick the wrong file (the success check catches this), and **hangs** cost a full timeout before RunCheck stops.
- **One LLM, free tier:** every call was answered by `gemini-3.5-flash-lite`; the Claude path was not run.

## 6. Code audit

A whole-repo audit after the evaluation (`docs/AUDIT.md`) found 13 issues, all reproduced and fixed with tests. The worst: a repo symlink could copy host files such as SSH keys into the sandbox, and non-UTF-8 output or a malformed LLM reply crashed the run. The evaluation was re-run afterwards with unchanged results.

## 7. Work split

| Member | Owned | Delivered |
|---|---|---|
| Luvya | Agent core | `agent.py`, `readme.py`, `diagnose.py`, `llm.py`, architecture diagram |
| Geetansh | Sandbox and tools | `sandbox.py`, `tools.py`, denylist, Docker tests |
| Vikas | Repair and verification | `repair.py`, `checks.py`, `report.py`, `cli.py`, README |
| Ravi | Evaluation and docs | `eval/`, real-repo runs, this report; user interviews (`docs/INTERVIEW_GUIDE.md`) |
