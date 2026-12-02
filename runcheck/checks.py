"""The three success checks. "Verified" means one of these passed, never just 'no errors printed'."""
from .readme import Check
from .sandbox import Result, Sandbox

EXPECT_MISSING = "[runcheck] expected output not found:"


def _probe(port: int, path: str, seconds: int) -> str:
    # Any HTTP answer below 500 proves the server is up and routing; curl is not in the slim image.
    return (
        "python -c \"import time,urllib.request as u,urllib.error as e\n"
        f"for _ in range({seconds}):\n"
        "  try:\n"
        f"    r=u.urlopen('http://127.0.0.1:{port}{path}',timeout=2); print('HTTP',r.status); raise SystemExit(0)\n"
        "  except e.HTTPError as x:\n"
        "    if x.code<500: print('HTTP',x.code); raise SystemExit(0)\n"
        "    print('HTTP',x.code); raise SystemExit(1)\n"
        "  except (OSError,e.URLError): time.sleep(1)\n"
        "  if not __import__('os').path.exists('/proc/'+open('/tmp/bg.pid').read().strip()):\n"
        "    print('server process exited'); raise SystemExit(1)\n"
        f"print('no answer on port {port} after {seconds}s'); raise SystemExit(1)\""
    )


def run_check(sb: Sandbox, check: Check, startup: int = 40) -> Result:
    if check.type == "web":
        start = sb.exec_background(check.cmd)
        if start.denied:
            return start
        probe = sb.exec(_probe(check.port, check.path, startup), timeout=startup + 20)
        log = sb.exec("tail -n 80 /tmp/bg.log", timeout=15).output
        if not probe.ok:
            sb.stop_background()
        return Result(check.cmd, probe.code, f"{log}\n[health] GET :{check.port}{check.path} -> {probe.output.strip()}")

    r = sb.exec(check.cmd)
    if check.type == "script" and r.ok and check.expect and check.expect not in r.output:
        return Result(r.cmd, 1, f"{r.output}\n{EXPECT_MISSING} {check.expect!r}")
    return r
