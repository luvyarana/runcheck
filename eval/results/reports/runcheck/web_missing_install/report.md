# RunCheck report

**Repo:** `eval/cases/web_missing_install`
**Result:** **VERIFIED** - web check passed
**Planner:** rules · **Commands run:** 3 · **Fixes:** 1 · **Time:** 4.7s

"Verified" means the success check passed in a fresh container. Fixes tagged *suggested* were tried but the run
did not reach a verified state, so treat them as leads, not answers.

## Corrected setup guide

1. Use **Python 3.11**.
2. `pip install -r requirements.txt`
3. Start the server: `python app.py` - then `GET http://localhost:5000/health` answers.

## Fixes

| # | Fix | Status |
|---|---|---|
| 1 | README never installs requirements.txt; add that step | verified |

## Patch

No file changes were needed.

## Timeline

| # | Where | Command | Result | Diagnosis |
|---|---|---|---|---|
| 1 | check | `python app.py` | exit 1 | MISSING_MODULE |
| 2 | step 1 | `pip install -r requirements.txt` | ok |  |
| 3 | check | `python app.py` | ok |  |

## Plan as first read from the README

- Python 3.11; Python 3.11 (from default)
- Steps: none
- Check (web): `python app.py`
