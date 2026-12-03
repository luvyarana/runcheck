"""Rule-based planner: README text + file tree -> setup steps, Python version, success check."""
import re
from dataclasses import dataclass, field

from .tools import read_file

SHELL_LANGS = {"", "bash", "sh", "shell", "console", "zsh", "terminal", "cmd", "powershell", "ps"}
KNOWN_HEADS = ("pip", "pip3", "python", "python3", "pytest", "flask", "uvicorn", "gunicorn",
               "streamlit", "cd", "export", "apt-get", "apt", "make")
SKIP = re.compile(r"^(git clone|python3? -m venv|virtualenv|source |\. |conda |\.\\|venv\\|"
                  r"deactivate|pip3? install --upgrade pip|pip3? install -U pip|set |python3? manage\.py createsuperuser)")
WEB_CMD = re.compile(r"\b(flask\s+run|uvicorn|gunicorn|streamlit\s+run|manage\.py\s+runserver)\b")
WEB_CODE = re.compile(r"\b(Flask\(|FastAPI\(|app\.run\(|uvicorn\.run\()")
SUPPORTED_PY = ["3.8", "3.9", "3.10", "3.11", "3.12", "3.13"]


@dataclass
class Check:
    type: str                 # "script" | "web" | "tests"
    cmd: str
    expect: str | None = None  # script: text that must appear in output
    port: int | None = None    # web
    path: str = "/"            # web


@dataclass
class Plan:
    python: str
    steps: list[str]
    check: Check
    notes: list[str] = field(default_factory=list)


def extract_commands(readme: str) -> list[str]:
    """Shell commands from fenced blocks and inline `code` spans, in document order."""
    found = []  # (position, command)
    for m in re.finditer(r"```([\w-]*)[^\n]*\n(.*?)```", readme, re.S):
        if m.group(1).lower() in SHELL_LANGS:
            for line in m.group(2).splitlines():
                found.append((m.start(), line))
    no_blocks = re.sub(r"```.*?```", lambda m: " " * len(m.group()), readme, flags=re.S)
    for m in re.finditer(r"`([^`\n]+)`", no_blocks):
        found.append((m.start(), m.group(1)))
    cmds = _clean(line for _, line in sorted(found, key=lambda x: x[0]))
    if not any(kind(c) in ("run", "test") for c in cmds):
        # Broken or nested fences (e.g. a whole README wrapped in ```markdown): scan every line instead.
        cmds = _clean(readme.splitlines())
    return cmds


def _clean(lines) -> list[str]:
    cmds = []
    for line in lines:
        line = re.sub(r"^\s*(\$|>|#\s)\s*", "", line).split(" #")[0].strip()
        if not line or SKIP.match(line) or head(line) not in KNOWN_HEADS:
            continue
        if line.split()[0] == "cd" and len(line.split()) != 2:
            continue  # prose like "cd into the folder"
        line = re.sub(r"^pip3\b", "pip", line)
        if line not in cmds:
            cmds.append(line)
    return cmds


def head(cmd: str) -> str:
    """First real word of a command, past any leading VAR=value assignments."""
    for w in cmd.split():
        if not re.match(r"^[A-Za-z_]\w*=", w):
            return w
    return ""


def kind(cmd: str) -> str:
    h = head(cmd)
    if h in ("pip", "apt-get", "apt") or "pip install" in cmd:
        return "install"
    if h == "pytest" or re.search(r"-m\s+(pytest|unittest)\b", cmd):
        return "test"
    if h in ("", "cd", "export"):
        return "env"
    return "run"


def python_version(readme: str, root: str) -> tuple[str, str]:
    """(version, source). Defaults to 3.11 when the repo does not say."""
    for f in (".python-version", "runtime.txt"):
        m = re.search(r"(3\.\d{1,2})", read_file(root, f))
        if m and m.group(1) in SUPPORTED_PY:
            return m.group(1), f
    m = re.search(r"[Pp]ython\s*(?:version\s*)?(?:>=|==|~=|v)?\s*(3\.\d{1,2})", readme)
    if m and m.group(1) in SUPPORTED_PY:
        return m.group(1), "README"
    return "3.11", "default"


def expected_output(readme: str) -> str | None:
    # Only explicit phrases: "it outputs the PDF to `out/report.pdf`" names a file, not text on stdout.
    m = re.search(r"(?:should (?:see|print|output|get)|expected output|you(?:'ll| will) see|it prints?)[^`\n]{0,80}`([^`\n]+)`",
                  readme, re.I)
    if m:
        return m.group(1).strip()
    m = re.search(r"(?:expected )?output[^\n]*\n+```[\w-]*\n(.*?)```", readme, re.I | re.S)
    return m.group(1).strip().splitlines()[0] if m and m.group(1).strip() else None


def web_port(cmd: str, code: str) -> int:
    m = re.search(r"(?:--port[ =]|-p\s+|--bind[ =]\S*:|:)(\d{4,5})\b", cmd) or re.search(r"port\s*=\s*(\d{4,5})", code)
    if m:
        return int(m.group(1))
    if "streamlit" in cmd:
        return 8501
    return 8000 if re.search(r"uvicorn|gunicorn|FastAPI|runserver", cmd + code) else 5000


def port_for(cmd: str, root: str) -> int:
    """Web port for a server command, reading the script it runs (or app.py) for `port=`."""
    script = re.search(r"python3?\s+(\S+\.py)", cmd)
    return web_port(cmd, read_file(root, script.group(1) if script else "app.py"))


def server_cmd(cmd: str) -> str:
    """Make sure a web server listens on all interfaces inside the container."""
    if re.search(r"flask\s+run", cmd) and "--host" not in cmd:
        return cmd + " --host 0.0.0.0"
    if "uvicorn" in cmd and "--host" not in cmd:
        return cmd + " --host 0.0.0.0"
    if re.search(r"runserver\s*$", cmd):
        return cmd + " 0.0.0.0:8000"
    return cmd


def plan(readme: str, root: str, files: list[str]) -> Plan:
    cmds = extract_commands(readme)
    py, py_src = python_version(readme, root)
    notes = [f"Python {py} (from {py_src})"]
    final_idx = max((i for i, c in enumerate(cmds) if kind(c) in ("run", "test")), default=None)
    servers = [i for i, c in enumerate(cmds) if kind(c) == "run" and WEB_CMD.search(c)]
    if servers and servers[-1] != final_idx:  # the server proves the project runs; later commands are clients
        notes.append("check is the server; skipped after it: " + ", ".join(cmds[servers[-1] + 1:]))
        final_idx = servers[-1]

    # Fold cd/export into a prefix, since each docker exec starts a fresh shell.
    steps, prefix = [], []
    for i, c in enumerate(cmds):
        if kind(c) == "env":
            if c.startswith("cd ") and c.split()[1].strip("/") not in {f.split("/")[0] for f in files}:
                continue  # `cd repo-name` after a clone: we are already there
            prefix.append(c)
            continue
        full = " && ".join(prefix + [c])
        if i == final_idx:
            return Plan(py, steps, infer_check(full, readme, root, files), notes)
        steps.append(full)

    # README has no run/test command: pick one from the tree.
    notes.append("README has no run or test command; inferred from the file tree")
    tests = [f for f in files if re.search(r"(^|/)(test_[^/]*|[^/]*_test)\.py$", f)]
    if tests:
        return Plan(py, steps, Check("tests", "python -m pytest -q"), notes)
    for entry in ("main.py", "app.py", "run.py", "manage.py"):
        if entry in files:
            return Plan(py, steps, infer_check(f"python {entry}", readme, root, files), notes)
    py_files = [f for f in files if f.endswith(".py") and "/" not in f]
    return Plan(py, steps, Check("script", f"python {py_files[0]}" if py_files else "python -c 'print(1)'"), notes)


def infer_check(cmd: str, readme: str, root: str, files: list[str]) -> Check:
    if kind(cmd.split(" && ")[-1]) == "test":
        return Check("tests", cmd)
    script = re.search(r"python3?\s+(\S+\.py)", cmd)
    code = read_file(root, script.group(1)) if script else read_file(root, "app.py")
    if WEB_CMD.search(cmd) or WEB_CODE.search(code):
        health = "/health" if re.search(r"['\"]/health['\"]", code + readme) else "/"
        return Check("web", server_cmd(cmd), port=web_port(cmd, code), path=health)
    return Check("script", cmd, expect=expected_output(readme))
