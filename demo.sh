#!/usr/bin/env bash
# End-to-end demo for the project video: run it while screen-recording (about 2 minutes).
# Needs Docker running and the package installed (see README).
set -u
cd "$(dirname "$0")"
[ -d .venv ] && source .venv/bin/activate
python -c "from eval.fault_injector import build; build()" >/dev/null   # (re)create eval/cases

title() { printf '\033[2J\033[H\033[1;36m==== %s ====\033[0m\n\n' "$1"; sleep 2; }
type_out() {  # type like a person: one key at a time, uneven pace, short pause on spaces
  local s="$1" i c
  for ((i = 0; i < ${#s}; i++)); do
    c="${s:i:1}"; printf '%s' "$c"
    if [ "$c" = " " ]; then sleep 0.1$((RANDOM % 9)); else sleep 0.0$((RANDOM % 6 + 3)); fi
  done
}
run() { printf '\033[1;32m$ \033[0m'; sleep 0.6; printf '\033[1;32m'; type_out "$*"; printf '\033[0m'; sleep 0.5; printf '\n'; "$@"; }

title "1. Input: a broken repo (renamed entry file + missing package). Its README:"
run cat eval/cases/multi_fault/README.md; sleep 4

title "2. RunCheck follows the README in a Docker sandbox, diagnoses, repairs, verifies"
run runcheck eval/cases/multi_fault; sleep 4

title "3. Output: corrected setup guide and the fixes it verified (report.md)"
run sed -n '1,22p' runcheck-out/multi_fault/report.md; sleep 6

title "4. Output: the patch for a human to review and apply (runcheck.patch)"
run sed -n '1,22p' runcheck-out/multi_fault/runcheck.patch; sleep 5

title "5. A web app whose README forgets to install requirements -> checked over HTTP"
run runcheck eval/cases/web_missing_install; sleep 3

title "6. A repo that needs an API key -> RunCheck stops honestly, never guesses a key"
run runcheck eval/cases/needs_secret; sleep 3

title "7. A real project straight from GitHub (classmate's Django CRM)"
run runcheck https://github.com/geetxnshgoyal/django-crm; sleep 3

title "8. Evaluation: RunCheck vs. baselines on the 17-repo test set"
run sed -n '1,8p' eval/results/results.md; sleep 6

title "9. Unit and live-sandbox tests"
run python -m pytest -q --no-header -p no:cacheprovider; sleep 4
