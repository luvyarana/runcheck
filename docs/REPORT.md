# RunCheck — Project Report

**Team:** Luvya, Geetansh, Vikas, Ravi · **Date:** 2026-12-03

## 1. Problem

Student repos often fail on a clean machine. The README forgets a package, omits the Python version, or points at a file that was renamed. The author loses hours, or submits a project that does not run. Our course's submission checklist requires a repo that runs from its README on a clean setup, so this matters directly to us. It matters to small open-source maintainers too.

RunCheck takes a repo, follows the README inside a disposable Docker container, and diagnoses every failure from the container's output. It repairs what it can and re-runs until a defined success check passes. If it cannot get there, it stops and says why. It hands back a corrected setup guide and a patch for a human to review.

## 2. Design

### 2.1 Loop

`Ingest → Plan → Execute → (Diagnose → Repair → Execute)* → Verify → Report`

- **Ingest** copies or shallow-clones the repo into a temporary folder. Two copies are kept: a pristine one and a working copy.
- **Plan** turns the README into setup steps, a Python version and a success check. The rule planner reads fenced and inline shell commands. It skips `git clone`, `cd <repo>` and venv activation, and folds `cd`/`export` into later commands, because each command runs in a fresh shell. The optional Claude planner returns the same structure, and its commands pass the same whitelist.
- **Execute** runs each step in the container under a timeout.
- **Diagnose** maps output and exit code to one of the proposal's decision branches using regex rules. Claude is consulted only for errors the rules cannot classify, and it can only choose a category.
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
| llm_once (baseline 2) | One Claude call writes the plan, run once, no repair. **Not run: no API key on the build machine** |
| runcheck | The agent, rule-based planner and classifier |
| runcheck+llm | The agent with Claude planner and classifier. **Not run: no API key** |

### 3.2 Results (`eval/results/results.md`, run 2026-12-03)

| System | Broken repos verified-running | Unfixable repos stopped correctly | Clean controls verified, no false fixes | Manual steps avoided | Mean time per repo |
|---|---|---|---|---|---|
| plain | 0/11 (0%) | 3/3 (100%)* | 3/3 | 0 | 5.0 s |
| **runcheck** | **11/11 (100%)** | **3/3 (100%)** | **3/3** | **12 (1.1 per repo)** | 5.8 s |

\* The plain script "stops" trivially because it never retries. RunCheck also names the reason: "requires a secret (OPENAI_API_KEY); not attempted", "requires a GPU / CUDA", "did not finish within the timeout".

"Manual steps avoided" counts the fixes RunCheck applied in runs that ended verified. Each one is a debugging step a student would otherwise do by hand. The multi-fault repo needed two, in sequence: first the renamed file, then the missing package that only showed up once the file ran.

### 3.3 What the numbers do and do not show

- **They show** the loop works end to end on every decision branch in the proposal, with no false fixes on clean repos and no looping on unfixable ones. The hang case costs one full timeout (≈ 61 s); every other case finishes in under 10 s.
- **They do not show** real-world accuracy. We designed these faults and wrote the rules that fix them, so 100% is the expected ceiling, not a claim about real repos. The first run of this eval was itself informative: our pytest template lacked a `conftest.py`, so pytest could not import the package. RunCheck correctly refused to "install" a local module and stopped. We fixed the template and added that failure as its own case (`local_import`), which RunCheck now repairs with `python -m pytest`.
- **Still to do:** run ~5 real classmate repos with `python -m eval.run_eval --repos URL,...`, and run both LLM systems once an API key is available. They plug into the same table.

## 4. Ethics

- **Honest output.** The proposal's main risk is a tool that says "works" when it does not. "Verified" is only ever claimed after a concrete check passes in a fresh container. Everything else is labelled *suggested*, and stops come with a reason.
- **No secrets.** RunCheck does not ask for, read from the host, or store API keys. Repos that need one are reported, not attempted.
- **Academic integrity.** RunCheck fixes setup, not assignments. It never edits the project's source code, only requirements files, README commands and the Python version. Failing tests are reported as a code problem, not "fixed".
- **Running strangers' code.** Running a repo is running untrusted code. The sandbox limits the damage, but it is not a security boundary against a determined attacker, especially with network access on. Users should run RunCheck on repos they are allowed to run.
- **Data.** In `--llm` mode the README, file list and error output are sent to the Anthropic API. Do not use `--llm` on private code you may not share.

## 5. Limitations

- **Controlled cases are easier than real repos.** Each case has one or two faults we designed. Results on real classmate repos (to be added by Ravi) will be lower, and are reported separately.
- **Network is open** inside the container so pip can reach PyPI. A PyPI-only egress proxy is the next step.
- **Scope:** Python, `requirements.txt` and pip only. Poetry, conda, system libraries (`apt`), databases and multi-service apps are out of scope.
- **Unpinning is a blunt fix.** It makes installs succeed, but the newest version may behave differently from what the author used. The patch shows every unpin so a human can choose a version.
- **Closest-file matching** can pick the wrong file when names are similar; the success check catches this, because the run must still pass.
- **Hangs** cost a full command timeout before RunCheck stops.
- **The LLM paths** (`--llm`, single-shot baseline) were not run in this evaluation because no API key was available on the build machine; see §3.

## 6. Work split

| Member | Owned | Delivered |
|---|---|---|
| Luvya | Agent core | `agent.py`, `readme.py`, `diagnose.py`, `llm.py`, architecture diagram |
| Geetansh | Sandbox and tools | `sandbox.py`, `tools.py`, denylist, Docker tests |
| Vikas | Repair and verification | `repair.py`, `checks.py`, `report.py`, `cli.py`, README |
| Ravi | Evaluation and docs | `eval/`, this report; real-repo runs, interviews and demo video still to do |
