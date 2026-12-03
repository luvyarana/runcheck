"""Isolated Docker sandbox: hardened container, repo copied in (never mounted), timed commands."""
import re
import shlex
import subprocess
import time
import uuid
from dataclasses import dataclass

DENYLIST = [
    (r"\bsudo\b", "sudo"),
    (r"\brm\s+-\w*[rR]\w*\s+(-\w+\s+)*(/|~|\*|\$HOME|\.\.)(\s|/?$)", "destructive rm -rf"),
    (r"\b(curl|wget)\b[^|;&]*\|\s*(sudo\s+)?(ba|z|da)?sh\b", "pipe from network to shell"),
    (r"\bmkfs\b|\bdd\s+if=", "disk write"),
    (r":\(\)\s*\{", "fork bomb"),
    (r"\bdocker\b", "nested docker"),
]


def blocked(cmd: str) -> str | None:
    """Return the reason a command is denied, or None if it may run."""
    for pattern, reason in DENYLIST:
        if re.search(pattern, cmd):
            return reason
    return None


@dataclass
class Result:
    cmd: str
    code: int
    output: str
    timed_out: bool = False
    denied: str | None = None

    @property
    def ok(self) -> bool:
        return self.code == 0 and not self.timed_out and not self.denied


def _docker(*args, timeout=600, check=True):
    # errors="replace": repo programs may print any bytes; strict UTF-8 decoding crashed the whole run.
    return subprocess.run(["docker", *args], capture_output=True, text=True, errors="replace",
                          timeout=timeout, check=check)


class Sandbox:
    """One disposable container per run. No volumes: the repo is copied in with `docker cp`."""

    def __init__(self, python="3.11", cpus="1", memory="1g", cmd_timeout=180):
        self.python, self.cpus, self.memory, self.cmd_timeout = python, cpus, memory, cmd_timeout
        self.name = None

    @property
    def image(self):
        return f"python:{self.python}-slim"

    def start(self, repo_dir: str):
        self.name = f"runcheck-{uuid.uuid4().hex[:10]}"
        # shortcut: network stays on so pip can reach PyPI; a PyPI-only egress proxy is the upgrade.
        _docker("run", "-d", "--init", "--name", self.name,
                "--cpus", self.cpus, "--memory", self.memory, "--pids-limit", "256",
                "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                "-e", "PIP_DISABLE_PIP_VERSION_CHECK=1", "-e", "PIP_ROOT_USER_ACTION=ignore",
                "-e", "PYTHONUNBUFFERED=1", "-w", "/work",
                self.image, "sleep", "infinity")
        _docker("cp", f"{repo_dir}/.", f"{self.name}:/work")
        return self

    def restart(self, repo_dir: str, python: str):
        """Fresh container on another Python version (installs are lost, so the plan restarts)."""
        self.stop()
        self.python = python
        return self.start(repo_dir)

    def put_file(self, host_path: str, rel_path: str):
        _docker("cp", host_path, f"{self.name}:/work/{rel_path}")

    def exec(self, cmd: str, timeout: int | None = None) -> Result:
        reason = blocked(cmd)
        if reason:
            return Result(cmd, 126, f"denied by RunCheck policy: {reason}", denied=reason)
        t = timeout or self.cmd_timeout
        start = time.monotonic()
        try:
            p = _docker("exec", self.name, "timeout", "-s", "KILL", str(t), "bash", "-c", cmd,
                        timeout=t + 30, check=False)
        except subprocess.TimeoutExpired:
            return Result(cmd, 137, "killed: host-side timeout", timed_out=True)
        out = (p.stdout + p.stderr)[-6000:]  # keep the tail; errors are at the end
        # 137 is also an OOM kill; only call it a timeout if the clock ran out.
        timed_out = p.returncode == 137 and time.monotonic() - start >= t - 1
        if p.returncode == 137 and not timed_out:
            out += "\nkilled: out of memory (container memory cap)"
        return Result(cmd, p.returncode, out, timed_out=timed_out)

    def exec_background(self, cmd: str) -> Result:
        """Start a long-running command (a web server) in its own process group."""
        self.stop_background()
        reason = blocked(cmd)
        if reason:
            return Result(cmd, 126, f"denied by RunCheck policy: {reason}", denied=reason)
        r = self.exec(f"setsid bash -c {shlex.quote(cmd)} > /tmp/bg.log 2>&1 < /dev/null & echo $! > /tmp/bg.pid",
                      timeout=15)
        return Result(cmd, r.code, r.output)

    def stop_background(self):
        self.exec("[ -f /tmp/bg.pid ] && kill -9 -- -$(cat /tmp/bg.pid) 2>/dev/null; rm -f /tmp/bg.pid; true",
                  timeout=15)

    def stop(self):
        if self.name:
            _docker("rm", "-f", self.name, check=False)
            self.name = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.stop()
