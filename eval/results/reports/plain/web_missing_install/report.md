# RunCheck report

**Repo:** `eval/cases/web_missing_install`
**Result:** **STOPPED** - failed at check (MISSING_MODULE)
**Planner:** rules · **Commands run:** 1 · **Fixes:** 0 · **Time:** 1.5s

"Verified" means the success check passed in a fresh container. Fixes tagged *suggested* were tried but the run
did not reach a verified state, so treat them as leads, not answers.

## Corrected setup guide

1. Use **Python 3.11**.
2. Start the server: `python app.py` - then `GET http://localhost:5000/health` answers.

## Fixes

| # | Fix | Status |
|---|---|---|
| - | none needed | - |

## Patch

No file changes were needed.

## Timeline

| # | Where | Command | Result | Diagnosis |
|---|---|---|---|---|
| 1 | check | `python app.py` | exit 1 | MISSING_MODULE |

## Plan as first read from the README

- Python 3.11; Python 3.11 (from default)
- Steps: none
- Check (web): `python app.py`
