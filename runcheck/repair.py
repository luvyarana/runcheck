"""Diagnosis -> candidate fixes, best first. The agent skips any fix whose key it already tried."""
import difflib
import os
import re
from dataclasses import dataclass, field

from .diagnose import Diagnosis
from .tools import package_for_import, pypi_info, read_text

REMOVED_STDLIB = {"distutils", "imp", "asynchat", "asyncore", "smtpd", "telnetlib", "cgi", "pipes"}
SERVER_TOOLS = {"pytest", "flask", "uvicorn", "gunicorn", "streamlit", "black", "ruff", "mypy", "jupyter"}
PY_NEWER_FIRST = ["3.12", "3.13", "3.11", "3.10"]
PY_OLDER_FIRST = ["3.11", "3.10", "3.9", "3.8"]


@dataclass
class Fix:
    key: tuple
    description: str
    commands: list[str] = field(default_factory=list)       # run in the container
    edits: dict[str, str] = field(default_factory=dict)     # repo file -> new content
    replace: tuple[str, str] | None = None                  # (old text, new text) in the failed command
    add_step: str | None = None                             # insert before the failed command
    python: str | None = None                               # restart on this Python version


@dataclass
class Context:
    work: str               # host working copy of the repo
    files: list[str]
    steps: list[str]
    failed_cmd: str
    python: str


def _ver(v: str) -> tuple:
    return tuple(int(x) for x in v.split("."))


def _read(ctx, rel):
    p = os.path.join(ctx.work, rel)
    return read_text(p).replace("\r\n", "\n") if os.path.isfile(p) else ""


def _req_file(ctx) -> str:
    m = re.search(r"-r\s+(\S+)", ctx.failed_cmd)
    if m and m.group(1) in ctx.files:
        return m.group(1)
    return "requirements.txt"


def _name(spec: str) -> str:
    return re.split(r"[=<>!~\[;@ ]", spec.strip(), maxsplit=1)[0].strip("'\"")


def relax_pins(text: str, names: set[str] | None) -> str:
    """Drop version pins for the named packages (all `==` pins when names is None)."""
    lower = {n.lower().replace("_", "-") for n in names} if names else None
    out = []
    for line in text.splitlines():
        n = _name(line).lower().replace("_", "-")
        if n and not line.lstrip().startswith(("#", "-")) and (
                (lower is None and "==" in line) or (lower and n in lower)):
            line = _name(line)
        out.append(line)
    return "\n".join(out) + "\n"


def add_requirement(text: str, pkg: str) -> str:
    if any(_name(l).lower() == pkg.lower() for l in text.splitlines()):
        return text
    return (text.rstrip("\n") + "\n" if text.strip() else "") + pkg + "\n"


def repair(d: Diagnosis, ctx: Context) -> list[Fix]:
    req = _req_file(ctx)
    k = d.kind

    if k == "MISSING_MODULE":
        top = d.detail.split(".")[0]
        if top in REMOVED_STDLIB:
            return [Fix(("python", v), f"`{top}` was removed from the standard library; use Python {v}", python=v)
                    for v in PY_OLDER_FIRST if _ver(v) < _ver(ctx.python)][:2]
        if f"{top}.py" in ctx.files or any(f.startswith(f"{top}/") for f in ctx.files):
            # A local module that is not on sys.path: an import-path problem, not an install problem.
            cmd = ctx.failed_cmd.split(" && ")[-1]
            if cmd.startswith("pytest"):
                return [Fix(("pythonpath", top), f"`{top}` is a local package pytest cannot import; run `python -m pytest`",
                            replace=(cmd, "python -m " + cmd))]
            if not cmd.startswith("PYTHONPATH="):
                return [Fix(("pythonpath", top), f"`{top}` is a local module not on the import path; set PYTHONPATH=.",
                            replace=(cmd, "PYTHONPATH=. " + cmd))]
            return []
        fixes = []
        if "requirements.txt" in ctx.files and not any("-r" in s and "requirements" in s for s in ctx.steps):
            fixes.append(Fix(("add_step", "pip install -r requirements.txt"),
                             "README never installs requirements.txt; add that step",
                             add_step="pip install -r requirements.txt"))
        pkg = package_for_import(d.detail)
        if pypi_info(pkg):
            note = f" (import `{d.detail}` is package `{pkg}`)" if pkg != top else ""
            fixes.append(Fix(("install", pkg), f"Install missing package `{pkg}`{note} and add it to {req}",
                             commands=[f"pip install {pkg}"], edits={req: add_requirement(_read(ctx, req), pkg)}))
        return fixes

    if k == "MISSING_COMMAND":
        if d.detail in SERVER_TOOLS:
            return [Fix(("install", d.detail), f"Install `{d.detail}` (README runs it but never installs it)",
                        commands=[f"pip install {d.detail}"], edits={req: add_requirement(_read(ctx, req), d.detail)})]
        return []

    if k == "BAD_PIN":
        name = _name(d.detail)
        text = _read(ctx, req)
        if not pypi_info(name):
            real = package_for_import(name)
            if real != name and pypi_info(real):
                new = "\n".join(real if _name(l).lower() == name.lower() else l for l in text.splitlines()) + "\n"
                return [Fix(("rename_pkg", name), f"`{name}` is not on PyPI; the package is `{real}`", edits={req: new})]
            return []
        fixes = []
        if name.lower() in text.lower():
            fixes.append(Fix(("relax", name), f"Pinned `{d.detail}` is not installable here; unpin `{name}` in {req}",
                             edits={req: relax_pins(text, {name})}))
        if d.detail in ctx.failed_cmd:
            fixes.append(Fix(("relax_cmd", name), f"Unpin `{d.detail}` in the install command",
                             replace=(d.detail, name)))
        return fixes

    if k == "VERSION_CONFLICT":
        names = set(filter(None, d.detail.split(",")))
        text = _read(ctx, req)
        fixes = []
        if names:
            fixes.append(Fix(("relax", tuple(sorted(names))),
                             f"Conflicting pins ({', '.join(sorted(names))}); unpin them in {req}",
                             edits={req: relax_pins(text, names)}))
        fixes.append(Fix(("relax", "all"), f"Unpin every `==` pin in {req} and let pip resolve",
                         edits={req: relax_pins(text, None)}))
        return fixes

    if k == "WRONG_PYTHON":
        order = PY_NEWER_FIRST if "." in d.detail else PY_OLDER_FIRST  # missing stdlib API -> newer Python
        return [Fix(("python", v), f"Needs a different Python (`{d.detail or d.evidence}`); retry on Python {v}",
                    python=v) for v in order if v != ctx.python][:2]

    if k == "MISSING_FILE":
        missing = d.detail.removeprefix("./")
        base = os.path.basename(missing)
        by_base = {}
        for f in ctx.files:
            by_base.setdefault(os.path.basename(f), f)
        match = difflib.get_close_matches(base, list(by_base), n=1, cutoff=0.6)
        if not match or missing not in ctx.failed_cmd:
            return []
        real = by_base[match[0]]
        return [Fix(("path", missing), f"`{missing}` does not exist; closest file is `{real}`",
                    replace=(missing, real))]

    return []  # NEEDS_SECRET, NEEDS_GPU, HANG, DENIED, OOM, OUTPUT_MISMATCH, TEST_FAILURES, UNKNOWN: stop


STOP_REASONS = {
    "NEEDS_SECRET": "requires a secret ({detail}); not attempted - RunCheck never asks for or stores keys",
    "NEEDS_GPU": "requires a GPU / CUDA; not available in the sandbox",
    "HARDCODED_PATH": "code reads {detail}, a path on the author's machine; that data is not in the repo",
    "NEEDS_INPUT": "the program waits for keyboard input (a login or prompt); RunCheck does not type for you",
    "MISSING_FILE": "a file the code or README needs does not exist and no similar file is in the repo: {detail}",
    "MISSING_MODULE": "module `{detail}` could not be installed or found",
    "MISSING_COMMAND": "command `{detail}` is not available and RunCheck does not know how to install it",
    "BAD_PIN": "`{detail}` cannot be installed and no fix applies",
    "VERSION_CONFLICT": "dependency conflict that unpinning did not resolve: {detail}",
    "WRONG_PYTHON": "no tried Python version worked: {detail}",
    "HANG": "command did not finish within the timeout: {detail}",
    "DENIED": "a README command was blocked by the safety policy ({detail})",
    "OOM": "ran out of memory under the sandbox memory cap",
    "OUTPUT_MISMATCH": "the script ran but the expected output never appeared",
    "TEST_FAILURES": "tests run but fail; that is a code bug, not a setup problem",
    "UNKNOWN": "unrecognised error: {evidence}",
}
