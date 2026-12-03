"""Integration tests against a real Docker daemon. Skipped when Docker is not running."""
import subprocess

import pytest

from eval.fault_injector import build
from runcheck import agent
from runcheck.sandbox import Sandbox

docker_up = subprocess.run(["docker", "info"], capture_output=True).returncode == 0
pytestmark = [pytest.mark.docker, pytest.mark.skipif(not docker_up, reason="Docker daemon not running")]


def test_sandbox_limits(tmp_path):
    (tmp_path / "hello.py").write_text("print('hi')")
    with Sandbox(cmd_timeout=5).start(str(tmp_path)) as sb:
        assert sb.exec("python hello.py").output.strip() == "hi"
        caps = sb.exec("grep CapEff /proc/self/status").output
        assert caps.split()[-1] == "0000000000000000"            # every capability dropped
        points = [line.split()[1] for line in sb.exec("cat /proc/mounts").output.splitlines()]
        assert not any(p.startswith(("/work", "/Users", "/home")) for p in points)  # repo copied in, never mounted
        t = sb.exec("sleep 30")
        assert t.timed_out                                        # killed at the per-command timeout
        assert sb.exec("sudo ls").denied
        latin1 = sb.exec("python -c 'import sys; sys.stdout.buffer.write(bytes([99, 97, 102, 233, 255]))'")
        assert latin1.ok and latin1.output.startswith("caf")    # non-UTF-8 output must not crash
        mem = sb.exec("cat /sys/fs/cgroup/memory.max").output.strip()
        assert mem == str(1024 ** 3)                              # 1 GiB cap


def test_end_to_end_fix_and_stop():
    cases = build()
    r = agent.run(cases["renamed_file"], cmd_timeout=60)
    assert r.status == "VERIFIED" and [f.key[0] for f in r.fixes] == ["path"]
    r = agent.run(cases["needs_secret"], cmd_timeout=60)
    assert r.status == "STOPPED" and "secret" in r.reason
