"""Write report.md (corrected guide + fixes), runcheck.patch (for human review) and runlog.json."""
import difflib
import json
import os
from dataclasses import asdict

from .agent import RunResult
from .tools import list_files


def make_patch(pristine: str, work: str) -> str:
    chunks = []
    for rel in sorted(set(list_files(pristine)) | set(list_files(work))):
        a, b = os.path.join(pristine, rel), os.path.join(work, rel)
        old = open(a, errors="replace").read().splitlines(True) if os.path.isfile(a) else []
        new = open(b, errors="replace").read().splitlines(True) if os.path.isfile(b) else []
        if old != new:
            chunks += difflib.unified_diff(old, new, f"a/{rel}" if old else "/dev/null", f"b/{rel}")
    return "".join(chunks)


def guide(r: RunResult) -> str:
    p = r.plan
    lines = [f"1. Use **Python {p.python}**."]
    for n, s in enumerate(p.steps, 2):
        lines.append(f"{n}. `{s}`")
    n = len(p.steps) + 2
    if p.check.type == "web":
        lines.append(f"{n}. Start the server: `{p.check.cmd}` - then `GET http://localhost:{p.check.port}{p.check.path}` answers.")
    elif p.check.type == "tests":
        lines.append(f"{n}. Run the tests: `{p.check.cmd}` - all pass.")
    else:
        exp = f" - prints `{p.check.expect}`" if p.check.expect else " - exits with code 0"
        lines.append(f"{n}. Run: `{p.check.cmd}`{exp}.")
    return "\n".join(lines)


def write(r: RunResult, out_dir: str, src: str) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    patch = make_patch(r.pristine, r.work)
    tag = "verified" if r.status == "VERIFIED" else "suggested"
    fixes = "\n".join(f"| {n} | {f.description} | {tag} |" for n, f in enumerate(r.fixes, 1)) or "| - | none needed | - |"
    timeline = "\n".join(
        f"| {e.n} | {e.target} | `{e.cmd[:70]}` | {'ok' if e.ok else 'exit ' + str(e.code)} | "
        f"{(e.diagnosis or {}).get('kind', '')} |" for e in r.events)
    md = f"""# RunCheck report

**Repo:** `{src}`
**Result:** **{r.status}** - {r.reason}
**Planner:** {r.planner} · **Commands run:** {len(r.events)} · **Fixes:** {len(r.fixes)} · **Time:** {r.seconds}s

"Verified" means the success check passed in a fresh container. Fixes tagged *suggested* were tried but the run
did not reach a verified state, so treat them as leads, not answers.

## Corrected setup guide

{guide(r)}

## Fixes

| # | Fix | Status |
|---|---|---|
{fixes}

## Patch

{"`runcheck.patch` in this folder. Review it, then apply it yourself with `git apply runcheck.patch`. RunCheck never changes your real repository." if patch else "No file changes were needed."}

## Timeline

| # | Where | Command | Result | Diagnosis |
|---|---|---|---|---|
{timeline}

## Plan as first read from the README

- Python {r.original_plan.python}; {'; '.join(r.original_plan.notes)}
- Steps: {', '.join(f'`{s}`' for s in r.original_plan.steps) or 'none'}
- Check ({r.original_plan.check.type}): `{r.original_plan.check.cmd}`
"""
    open(os.path.join(out_dir, "report.md"), "w").write(md)
    if patch:
        open(os.path.join(out_dir, "runcheck.patch"), "w").write(patch)
    log = {"src": src, "status": r.status, "reason": r.reason, "seconds": r.seconds, "planner": r.planner,
           "original_plan": asdict(r.original_plan), "final_plan": asdict(r.plan),
           "fixes": [{**asdict(f), "status": tag} for f in r.fixes], "events": [asdict(e) for e in r.events]}
    open(os.path.join(out_dir, "runlog.json"), "w").write(json.dumps(log, indent=2, default=str))
    return log
