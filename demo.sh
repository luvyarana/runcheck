#!/usr/bin/env bash
# Demo for the project video: run it while screen-recording (about 3 minutes).
# Needs Docker running and the package installed (see README).
set -u
cd "$(dirname "$0")"
[ -d .venv ] && source .venv/bin/activate
python -c "from eval.fault_injector import build; build()" >/dev/null   # (re)create eval/cases

title() { printf '\033[2J\033[H\033[1;36m==== %s ====\033[0m\n\n' "$1"; sleep 2; }

title "1. A broken repo: renamed file + missing package -> RunCheck repairs and verifies"
cat eval/cases/multi_fault/README.md; sleep 3
runcheck eval/cases/multi_fault
sleep 4
title "1b. The patch RunCheck writes for a human to review"
sed -n '1,24p' runcheck-out/multi_fault/runcheck.patch; sleep 4

title "2. A web app whose README forgets to install requirements -> web check over HTTP"
runcheck eval/cases/web_missing_install

title "3. A repo that needs an API key -> RunCheck stops honestly, never guesses a key"
runcheck eval/cases/needs_secret

title "4. A real classmate repo from GitHub (Django CRM)"
runcheck https://github.com/geetxnshgoyal/django-crm

title "5. Evaluation results on the 17-repo test set (eval/results/results.md)"
sed -n '1,8p' eval/results/results.md

title "6. Unit and sandbox tests"
python -m pytest -q 2>&1 | tail -1
