"""Run RunCheck and the baselines on every case and write eval/results/.

python -m eval.run_eval [--cases a,b] [--repos URL,URL]
Systems:
  plain      - baseline 1: run the README commands once, in order, same success check, no repair
  llm_once   - baseline 2: one LLM call writes the setup plan, run once, no repair (needs ANTHROPIC_API_KEY or GEMINI_API_KEY)
  runcheck   - the agent, rule mode
  runcheck+llm - the agent with the LLM planner/classifier (same keys)
"""
import argparse
import json
import os
import shutil
import time

from runcheck import agent, llm, report

from .fault_injector import CASES, build

HERE = os.path.dirname(__file__)
SYSTEMS = {
    "plain": dict(use_llm=False, repair_enabled=False),
    "llm_once": dict(use_llm=True, repair_enabled=False),
    "runcheck": dict(use_llm=False, repair_enabled=True),
    "runcheck+llm": dict(use_llm=True, repair_enabled=True),
}


def last_kind(r):
    return next(((e.diagnosis or {}).get("kind") for e in reversed(r.events) if e.diagnosis), None)


def score(case, expected, stop_kind, r):
    verified = r.status == "VERIFIED"
    if expected == "fix":
        correct = verified
    elif expected == "stop":  # an unfixable repo is handled correctly only if it stops for the right reason
        correct = (not verified) and last_kind(r) == stop_kind and "budget" not in r.reason
    else:  # a real repo: nobody knows the right answer in advance
        correct = None
    return {"case": case, "expected": expected, "status": r.status, "reason": r.reason, "correct": correct,
            "fixes": len(r.fixes) if verified else 0, "commands": len(r.events), "seconds": r.seconds,
            "planner": r.planner, "stop_kind": last_kind(r) if not verified else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", help="comma-separated subset")
    ap.add_argument("--repos", help="comma-separated real repo URLs (expected outcome unknown; reported separately)")
    ap.add_argument("--systems", default=",".join(SYSTEMS))
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--out", default=os.path.join(HERE, "results"), help="results folder")
    a = ap.parse_args()

    paths = build()
    names = a.cases.split(",") if a.cases else list(CASES)
    systems = [s for s in a.systems.split(",") if llm.available() or "llm" not in s]
    skipped = [s for s in a.systems.split(",") if s not in systems]
    out_dir = a.out
    shutil.rmtree(os.path.join(out_dir, "reports"), ignore_errors=True)
    rows = []
    jobs = [(n, paths[n], CASES[n][2], CASES[n][3]) for n in names]
    jobs += [(u, u, "unknown", None) for u in (a.repos.split(",") if a.repos else [])]
    for case, src, expected, stop_kind in jobs:
        for system in systems:
            t = time.monotonic()
            r = agent.run(src, cmd_timeout=a.timeout, max_steps=30, max_seconds=900, **SYSTEMS[system])
            label = os.path.basename(case.rstrip("/"))
            # Name local cases relative to the repo, so published reports do not carry the author's home path.
            shown = os.path.relpath(src, os.path.dirname(HERE)) if os.path.isdir(src) else src
            report.write(r, os.path.join(out_dir, "reports", system, label), shown)
            shutil.rmtree(os.path.dirname(r.work), ignore_errors=True)
            row = {"system": system, **score(label, expected, stop_kind, r)}
            rows.append(row)
            mark = "-" if row["correct"] is None else row["correct"]
            print(f"{system:13} {label:22} {row['status']:9} correct={mark!s:5} "
                  f"fixes={row['fixes']} {time.monotonic() - t:5.1f}s  {row['reason']}")

    os.makedirs(out_dir, exist_ok=True)
    json.dump({"rows": rows, "skipped_systems": skipped}, open(os.path.join(out_dir, "results.json"), "w"), indent=2)
    open(os.path.join(out_dir, "results.md"), "w").write(summary(rows, systems, skipped))
    print(summary(rows, systems, skipped))


def summary(rows, systems, skipped):
    def pct(a, b):
        return f"{a}/{b} ({100 * a / b:.0f}%)" if b else "-"

    md = ["# RunCheck evaluation results", "",
          "| System | Broken repos verified-running | Unfixable repos stopped correctly | Clean controls verified, no false fixes | "
          "Manual steps avoided (fixes in verified runs) | Mean time |",
          "|---|---|---|---|---|---|"]
    for s in systems:
        rs = [r for r in rows if r["system"] == s and r["expected"] != "unknown"]
        broken = [r for r in rs if r["expected"] == "fix" and not r["case"].startswith("clean_")]
        stops = [r for r in rs if r["expected"] == "stop"]
        clean = [r for r in rs if r["case"].startswith("clean_")]
        fixes = sum(r["fixes"] for r in broken)
        mean_t = sum(r["seconds"] for r in rs) / len(rs) if rs else 0
        md.append(f"| {s} | {pct(sum(r['correct'] for r in broken), len(broken))} | "
                  f"{pct(sum(r['correct'] for r in stops), len(stops))} | {pct(sum(r['correct'] and not r['fixes'] for r in clean), len(clean))} | "
                  f"{fixes} total, {fixes / len(broken):.1f} per repo | {mean_t:.1f}s |" if broken else f"| {s} | - | - | - | - | - |")
    if skipped:
        md += ["", f"Skipped (no LLM API key): {', '.join(skipped)}."]
    md += ["", "## Per case", "", "| System | Case | Expected | Status | Correct | Fixes | Reason |", "|---|---|---|---|---|---|---|"]
    md += [f"| {r['system']} | {r['case']} | {r['expected']} | {r['status']} | "
           f"{'-' if r['correct'] is None else 'yes' if r['correct'] else 'no'} | "
           f"{r['fixes']} | {r['reason']} |" for r in rows]
    return "\n".join(md) + "\n"


if __name__ == "__main__":
    main()
