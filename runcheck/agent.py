"""The RunCheck loop: execute -> diagnose -> repair -> retry, until the success check passes or it stops."""
import copy
import os
import re
import shutil
import tempfile
import time
from dataclasses import asdict, dataclass, field

from . import llm
from . import readme as rules
from .checks import run_check
from .diagnose import diagnose
from .repair import STOP_REASONS, Context, Fix, repair
from .sandbox import Sandbox
from .tools import clone_repo, find_readme, list_files, read_file, read_text


@dataclass
class Event:
    n: int
    target: str          # "step 2" or "check"
    cmd: str
    ok: bool
    code: int
    output: str
    diagnosis: dict | None = None
    fix: str | None = None


@dataclass
class RunResult:
    status: str                  # "VERIFIED" | "STOPPED"
    reason: str
    original_plan: rules.Plan
    plan: rules.Plan
    fixes: list[Fix] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    pristine: str = ""
    work: str = ""
    readme_name: str = ""
    seconds: float = 0.0
    planner: str = "rules"


def make_plan(work: str, use_llm: bool):
    files = list_files(work)
    name = find_readme(work)
    text = read_file(work, name) if name else ""
    if use_llm and llm.available():
        p = llm.plan(text, files, work)
        if p:
            return p, "llm", name
    return rules.plan(text, work, files), "rules", name


def run(src: str, *, use_llm=False, max_steps=30, max_seconds=1200, cmd_timeout=180,
        overrides: dict | None = None, log=lambda *_: None, repair_enabled=True) -> RunResult:
    """repair_enabled=False gives the plain-script baseline: run the README once, same check."""
    t0 = time.monotonic()
    tmp = tempfile.mkdtemp(prefix="runcheck-")
    try:
        pristine = clone_repo(src, os.path.join(tmp, "original"))
        work = shutil.copytree(pristine, os.path.join(tmp, "work"), symlinks=True)
        plan, planner, readme_name = make_plan(work, use_llm)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    for k, v in (overrides or {}).items():
        if v is not None:
            setattr(plan.check if k in ("type", "cmd", "expect", "port", "path") else plan, k, v)
    if plan.check.type == "web" and not plan.check.port:  # e.g. --check web on a repo planned as a script
        plan.check.port = rules.port_for(plan.check.cmd, work)
    original = copy.deepcopy(plan)
    log("plan", planner, plan)

    res = RunResult("STOPPED", "", original, plan, pristine=pristine, work=work,
                    readme_name=readme_name, planner=planner)
    tried, seen = set(), set()
    sb = Sandbox(python=plan.python, cmd_timeout=cmd_timeout)
    i = 0
    try:
        sb.start(work)
        while True:
            if len(res.events) >= max_steps:
                res.reason = f"step budget reached ({max_steps} commands)"
                break
            if time.monotonic() - t0 > max_seconds:
                res.reason = f"time budget reached ({max_seconds}s)"
                break

            at_check = i >= len(plan.steps)
            r = run_check(sb, plan.check) if at_check else sb.exec(plan.steps[i])
            ev = Event(len(res.events) + 1, "check" if at_check else f"step {i + 1}", r.cmd, r.ok, r.code, r.output[-3000:])
            res.events.append(ev)
            if r.ok:
                log("ok", ev)
                if at_check:
                    res.status, res.reason = "VERIFIED", f"{plan.check.type} check passed"
                    break
                i += 1
                continue

            d = diagnose(r, plan.check.type if at_check else None)
            if d.kind == "UNKNOWN" and use_llm and llm.available():
                d = llm.classify(r.output, r.cmd) or d
            ev.diagnosis = asdict(d)
            ctx = Context(work, list_files(work), plan.steps, r.cmd, plan.python)
            todo = [f for f in repair(d, ctx) if f.key not in tried] if repair_enabled else []
            log("fail", ev)
            if not todo:
                if not repair_enabled:
                    res.reason = f"failed at {ev.target} ({d.kind})"
                elif d.signature in seen:
                    res.reason = f"same error again after trying every fix for it: {d.kind} {d.detail}".strip()
                else:
                    res.reason = STOP_REASONS.get(d.kind, d.kind).format(detail=d.detail, evidence=d.evidence)
                break
            seen.add(d.signature)
            fix = todo[0]
            tried.add(fix.key)
            res.fixes.append(fix)
            ev.fix = fix.description
            log("fix", fix)
            i = apply_fix(fix, sb, plan, res, work, i, at_check)
            if fix.python:  # new container: earlier installs are gone, so those fixes may be needed again
                tried = {k for k in tried if k[0] == "python"}
                seen.clear()
    except BaseException:  # the caller never gets a result, so nobody else will clean up
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    finally:
        sb.stop()
        res.seconds = round(time.monotonic() - t0, 1)
    return res


def replace_name(text: str, old: str, new: str) -> str:
    """Replace `old` only as a whole name, so fixing `main.py` -> `run.py` leaves `domain.py` alone."""
    return re.sub(rf"(?<![\w.-]){re.escape(old)}(?![\w-]|\.\w)", lambda _: new, text)


def apply_fix(fix: Fix, sb: Sandbox, plan: rules.Plan, res: RunResult, work: str, i: int, at_check: bool) -> int:
    """Apply a fix to the host working copy and the container; return the step index to retry."""
    for rel, content in fix.edits.items():
        with open(os.path.join(work, rel), "w") as f:
            f.write(content)
        sb.put_file(os.path.join(work, rel), rel)
    if fix.replace:
        old, new = fix.replace
        if at_check:
            plan.check.cmd = replace_name(plan.check.cmd, old, new)
        else:
            plan.steps[i] = replace_name(plan.steps[i], old, new)
        if res.readme_name:  # propose the same correction in the README
            p = os.path.join(work, res.readme_name)
            text = read_text(p)
            if replace_name(text, old, new) != text:
                open(p, "w").write(replace_name(text, old, new))
    if fix.add_step:
        plan.steps.insert(i, fix.add_step)
    for cmd in fix.commands:
        r = sb.exec(cmd)
        res.events.append(Event(len(res.events) + 1, "fix", cmd, r.ok, r.code, r.output[-3000:]))
    if fix.python:
        plan.python = fix.python
        sb.restart(work, fix.python)
        return 0
    return i
