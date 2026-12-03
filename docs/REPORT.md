# RunCheck — Project Report

**Team:** Luvya, Geetansh, Vikas, Ravi · **Date:** 2026-12-03

## 1. Problem

Student repos often fail on a clean machine. The README forgets a package, omits the Python version, or points at a file that was renamed. The author loses hours, or submits a project that does not run. Our course's submission checklist requires a repo that runs from its README on a clean setup, so this matters directly to us. It matters to small open-source maintainers too.

RunCheck takes a repo, follows the README inside a disposable Docker container, and diagnoses every failure from the container's output. It repairs what it can and re-runs until a defined success check passes. If it cannot get there, it stops and says why. It hands back a corrected setup guide and a patch for a human to review.

## 2. Design

### 2.1 Loop

`Ingest → Plan → Execute → (Diagnose → Repair → Execute)* → Verify → Report`

- **Ingest** copies or shallow-clones the repo into a temporary folder. Two copies are kept: a pristine one and a working copy.
- **Plan** turns the README into setup steps, a Python version and a success check. The rule planner reads fenced and inline shell commands. It skips `git clone`, `cd <repo>` and venv activation, and folds `cd`/`export` into later commands, because each command runs in a fresh shell. The optional LLM planner (Claude or Gemini) returns the same structure. Its plan is held to the README: every setup step and the success check must appear in the README (the one allowed addition is installing a requirements file that exists), and every command passes the same whitelist.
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

`tests/test_docker.py` checks these limits on a live container: effective capabilities are `0`, no host path is mounted, the memory cap is 1 GiB, a `sleep 30` is killed at a 5 s timeout, and `sudo` is refused.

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

† Before plans were held to the README (§3.5), the single-shot LLM scored 2/11: it also silently corrected the `requirement.txt` typo. Now that it must copy README commands exactly, it copies the typo and scores 1/11, and correcting the typo is left to RunCheck's repair step, where the fix is visible in the patch. The one case it still fixes is `web_missing_install`: it adds the forgotten `pip install -r requirements.txt` from the file list. It cannot fix anything that only shows up when the code runs.

\* The baselines "stop" trivially because they never retry. RunCheck also names the reason: "requires a secret (OPENAI_API_KEY); not attempted", "requires a GPU / CUDA", "did not finish within the timeout".

"Manual steps avoided" counts the fixes RunCheck applied in runs that ended verified. Each one is a debugging step a student would otherwise do by hand. The multi-fault repo needed two, in sequence: first the renamed file, then the missing package that only showed up once the file ran.

### 3.3 What the numbers do and do not show

- **They show** the loop works end to end on every decision branch in the proposal, with no false fixes on clean repos and no looping on unfixable ones. The hang case costs one full timeout (≈ 61 s); every other case finishes in under 10 s.
- **They do not show** real-world accuracy. We designed these faults and wrote the rules that fix them, so 100% is the expected ceiling, not a claim about real repos. The first run of this eval was itself informative: our pytest template lacked a `conftest.py`, so pytest could not import the package. RunCheck correctly refused to "install" a local module and stopped. We fixed the template and added that failure as its own case (`local_import`), which RunCheck now repairs with `python -m pytest`.
- **The LLM adds little on top of the rules here**, which is expected: our controlled READMEs are tidy, and the rules were written for these faults. runcheck+llm needed one fewer repair (11 vs 12) because its plan already included the forgotten install step.

### 3.4 Real repos: five public Python repos by a classmate

We ran RunCheck on every public Python repo of our teammate Geetansh (`github.com/geetxnshgoyal`) that fits the MVP scope (Python plus `requirements.txt` or pip commands in the README). Nobody edited these repos for the test. Results are in `eval/results_real/`.

**First pass (v1)** exposed three RunCheck bugs, none of which the controlled cases had:

1. `django-crm`'s `requirements.txt` is UTF-16. That is what Windows PowerShell writes for `pip freeze > requirements.txt`, and RunCheck crashed reading it.
2. Its README is wrapped in a ```` ```markdown ```` fence, so the fenced-block parser found no commands. RunCheck also did not know Django's `runserver` is a web server.
3. `cyber-incident` starts its server with `PYTHONPATH=. uvicorn …`; the planner dropped commands that begin with an environment variable. `spook` imports `from google.cloud import firestore`; RunCheck installed the unrelated package `google` instead of `google-cloud-firestore`.

All three were fixed in shared code with regression tests (`tests/test_units.py`, "found on real repos").

**Final pass:**

| Repo | What it is | RunCheck | Plain baseline | Right answer? |
|---|---|---|---|---|
| django-crm | Django CRM | **VERIFIED**: `runserver` answers on :8000 | VERIFIED | ✅ |
| cyber-incident | FastAPI incident-response env | **VERIFIED**: uvicorn answers on :8000 | VERIFIED | ✅ |
| spook | Google Cloud service | **STOPPED**: installed `google-cloud-firestore`, then needs GCP credentials | stopped at `No module named 'google'` (wrong reason) | ✅ correct stop |
| uidai | Aadhaar data analysis | **STOPPED**: code reads `/Users/…/Downloads/…`; the dataset is not in the repo | stopped, unexplained | ✅ correct stop |
| Instagram-CLI-python | Interactive Instagram client | **STOPPED**: waits for a keyboard login | stopped, unexplained | ✅ correct stop |

**What we learned.** On real student repos the common failures were missing data, secrets and interactive logins. These are exactly the cases where the honest answer is "stop and say why". RunCheck gave a correct, specific reason on all three. The plain baseline only shows an exit code. The two repos that could run did run, and both systems verified them once the planner could read their READMEs. The planner improvements helped the baseline too, because both use it. The gap between the systems on real repos is therefore mostly **diagnosis quality**, not repair count: RunCheck made 1 repair here (`spook`), against 12 on the controlled set. Five repos from one author is a small sample, so we do not claim a success rate for real repos.

### 3.5 What happened when the LLM planned: three failures we fixed

Running the LLM systems turned up three problems. Each one made RunCheck **worse** with the LLM than without it, and each is now fixed with a regression test:

1. **The model redefined success.** For `Instagram-CLI-python` it replaced "run the app" with `python -c "import main"`. For `spook` it used `python -c "import app; print('OK')"` and invented the expected output `OK`. Both passed, so RunCheck reported **VERIFIED for two apps that cannot run**. This is exactly the failure the proposal warned about. Fix: the check and any expected output must come from the README, and a `python -c` one-liner is never a check.
2. **The model invented a setup step.** For `cyber-incident` it added `pip install -e .`, which the README never asks for. It failed on the repo's broken `pyproject.toml` build backend (`setuptools.backends._legacy`, which does not exist), so the LLM run failed where the rule run verified. Fix: LLM steps must appear in the README, except installing a requirements file that exists in the repo.
3. **The model ran the server as a setup step.** For the Flask cases it listed `python app.py` both as a step and as the check. The step never exits, so three runs timed out (9/11 broken, 2/3 clean in that run). Fix: steps that repeat the check or start a server are removed, matching the rule planner.

**Lesson.** The README is the specification; the LLM may only interpret it. Every useful thing the model did fits inside that rule (reading messy READMEs, noticing a requirements file the README forgets). Every harmful thing broke it (weaker checks, invented steps). With the rule enforced in code, the LLM systems match the rule systems on every real repo, and none of them claims a false success.

**Real repos, final run (all four systems):**

| Repo | plain | llm_once | runcheck | runcheck+llm |
|---|---|---|---|---|
| django-crm | VERIFIED | VERIFIED | VERIFIED | VERIFIED |
| cyber-incident | VERIFIED | VERIFIED | VERIFIED | VERIFIED |
| spook | stopped (wrong reason) | stopped (wrong reason) | stopped: GCP credentials | stopped: GCP credentials |
| uidai | stopped | stopped | stopped: data on author's machine | stopped: data on author's machine |
| Instagram-CLI-python | stopped | stopped | stopped: keyboard login | stopped: keyboard login |

## 4. Ethics

- **Honest output.** The proposal's main risk is a tool that says "works" when it does not. "Verified" is only ever claimed after a concrete check passes in a fresh container. Everything else is labelled *suggested*, and stops come with a reason.
- **No secrets.** RunCheck does not ask for, read from the host, or store API keys. Repos that need one are reported, not attempted.
- **Academic integrity.** RunCheck fixes setup, not assignments. It never edits the project's source code, only requirements files, README commands and the Python version. Failing tests are reported as a code problem, not "fixed".
- **Running strangers' code.** Running a repo is running untrusted code. The sandbox limits the damage, but it is not a security boundary against a determined attacker, especially with network access on. Users should run RunCheck on repos they are allowed to run.
- **Data.** In `--llm` mode the README, file list and error output are sent to the LLM provider (Anthropic or Google). On Google AI Studio's free tier, Google may use what is sent to improve its products. Our evaluation sent only public repos (our own templates and a classmate's public GitHub repos). Do not use `--llm` on private code you may not share.
- **The model is not the judge.** Because the model tried to weaken the success check (§3.5), RunCheck never lets it decide what "works" means.

## 5. Limitations

- **Controlled cases are easier than real repos.** Each case has one or two faults we designed. The real-repo sample (§3.4) is 5 repos from one author: enough to find bugs, too small for a success rate.
- **Data and credentials.** Many real projects need a dataset or cloud account that is not in the repo. RunCheck stops on these by design.
- **Network is open** inside the container so pip can reach PyPI. A PyPI-only egress proxy is the next step.
- **Scope:** Python, `requirements.txt` and pip only. Poetry, conda, system libraries (`apt`), databases and multi-service apps are out of scope.
- **Unpinning is a blunt fix.** It makes installs succeed, but the newest version may behave differently from what the author used. The patch shows every unpin so a human can choose a version.
- **Closest-file matching** can pick the wrong file when names are similar; the success check catches this, because the run must still pass.
- **Hangs** cost a full command timeout before RunCheck stops.
- **LLM results are one model on the free tier.** All LLM calls were answered by `gemini-3.5-flash-lite`, because newer models were overloaded; results vary between runs (§3.2). The Claude path was not run.

## 6. Code audit

After the evaluation we audited the whole repo (`docs/AUDIT.md`). It found 13 issues, all reproduced and all fixed with tests: 3 must-fix (a symlink could copy host files such as SSH keys into the sandbox; non-UTF-8 program output crashed the run; a malformed LLM reply crashed the run), 7 should-fix (including a path correction that corrupted other file names in the patch, a false OUTPUT_MISMATCH from the word "outputs", and the real-repo table marking successful runs as incorrect), and 3 small clean-ups. The evaluation was re-run afterwards (§3).

## 7. Work split

| Member | Owned | Delivered |
|---|---|---|
| Luvya | Agent core | `agent.py`, `readme.py`, `diagnose.py`, `llm.py`, architecture diagram |
| Geetansh | Sandbox and tools | `sandbox.py`, `tools.py`, denylist, Docker tests |
| Vikas | Repair and verification | `repair.py`, `checks.py`, `report.py`, `cli.py`, README |
| Ravi | Evaluation and docs | `eval/`, real-repo runs, this report; user interviews (`docs/INTERVIEW_GUIDE.md`) |
