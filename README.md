# RunCheck

An agent that takes a Python repo, follows its README inside an isolated Docker container, diagnoses each failure, repairs it, and re-runs until a real success check passes — or stops and says honestly why it could not.

Output: a corrected setup guide, a patch for a human to review, and a run log that tags each fix as **verified** or **suggested**. RunCheck never touches your real repository.

```mermaid
flowchart LR
    URL[repo URL or path] --> Ingest[Ingest] --> Plan[Plan] --> Exec[Execute step]
    Exec -->|ok| Verify[Success check]
    Exec -->|fail| Diag[Diagnose]
    Verify -->|fail| Diag
    Diag -->|untried fix| Fix[Repair] --> Exec
    Diag -->|secret / GPU / hang / budget| Stop[Stop + report]
    Verify -->|pass| Report[Guide + patch + log]
    Stop --> Report
```

## Requirements

- Docker (running)
- Python 3.11+
- Optional, for `--llm`: `ANTHROPIC_API_KEY` (Claude) or `GEMINI_API_KEY` (Gemini, free tier from Google AI Studio). Without either, RunCheck uses its rule-based planner. With both, `RUNCHECK_PROVIDER=anthropic|gemini` picks one; `RUNCHECK_MODEL` / `RUNCHECK_GEMINI_MODEL` override the model.

## Install

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev,llm,gemini]'
```

## Run

```bash
runcheck https://github.com/<owner>/<repo>
```

```bash
runcheck path/to/local/repo --llm
```

Example output:

```
[plan:rules] Python 3.11, 1 setup step(s), script check: python main.py
  ✓ step 1: pip install -r requirements.txt
  ✗ check: python main.py  [exit 2] -> MISSING_FILE main.py
  ↻ fix: `main.py` does not exist; closest file is `run.py`
  ✗ check: python run.py  [exit 1] -> MISSING_MODULE tabulate
  ↻ fix: Install missing package `tabulate` and add it to requirements.txt
  ✓ check: python run.py

VERIFIED: script check passed  (2 fix(es), 5.6s)
report: runcheck-out/multi_fault/report.md
```

Results go to `runcheck-out/<repo>/`: `report.md`, `runcheck.patch` (apply it yourself with `git apply`), `runlog.json`.

Useful flags: `--check script|web|tests`, `--cmd`, `--expect TEXT`, `--port`, `--path /health`, `--python 3.10`, `--timeout` (per command, default 180 s), `--max-steps` (default 30), `--max-minutes` (default 20).

## Success checks

| Check | Passes when |
|---|---|
| script | the run command exits 0 and, if the README states an expected output, prints it |
| web | the server answers `GET :port/path` with a status below 500 |
| tests | the test command exits 0 |

## What it can repair

| Failure | Repair |
|---|---|
| `ModuleNotFoundError: X` | add the missing `pip install -r requirements.txt` step, or install the right package (`cv2` → `opencv-python-headless`, `yaml` → `pyyaml`, …) and add it to requirements |
| Version that does not exist / will not build | unpin it |
| Conflicting pins | unpin the conflicting packages, then all `==` pins |
| Wrong Python | switch the container to another Python version |
| Path in README does not exist | use the closest matching file, and correct the README |
| Tool not installed (`pytest`, `flask`, …) | install it |
| Needs an API key / `.env`, a GPU, hangs, runs out of memory, tests fail, same error after every fix, budget reached | **stop** and say why |

## Safety

- Container: `--cap-drop ALL`, `no-new-privileges`, `--cpus 1`, `--memory 1g`, `--pids-limit 256`, `--init`, no volume mounts. The repo is copied in from a disposable clone. Symlinks that point outside the repo are deleted before anything is copied, so a repo cannot pull your files (e.g. `~/.ssh`) into the container.
- Every command runs under a timeout and passes a denylist first (`sudo`, destructive `rm -rf`, `curl … | sh`, `mkfs`/`dd`, fork bombs, nested `docker`).
- Step budget and time budget per run.
- README text is data. The LLM never runs commands: its plan is filtered through the same command whitelist as the rule planner, and it can only pick a diagnosis from a fixed list. RunCheck never asks for or stores secrets.
- Known gap: the container has network access so pip can reach PyPI.

## Tests and evaluation

```bash
pytest
```

```bash
python -m eval.run_eval
```

The eval builds 17 controlled cases (`eval/fault_injector.py`), runs RunCheck and the baselines, and writes `eval/results/results.md`. Real repos: `--repos URL,URL --out eval/results_real`.

## Docs

- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
- [Tracker](docs/TRACKER.md)
- [Walkthrough](docs/WALKTHROUGH.md)
- [Demo video](docs/RunCheck_demo.mp4) (2 min 20 s, end-to-end run)
- [Report](docs/REPORT.md) ([PDF, 3 pages](docs/REPORT.pdf))
- [Technical report](docs/TECHNICAL_REPORT.md) (design, ethics, limitations)
- [Code audit](docs/AUDIT.md)

## Team

**Avengers Doomsday:** Luvya (agent core), Geetansh (sandbox and tools), Vikas (repair and verification), Ravi (evaluation and docs).
