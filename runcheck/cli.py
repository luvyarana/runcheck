"""runcheck <repo-url-or-path>: follow the README in a sandbox, repair, verify, report."""
import argparse
import os
import re
import shutil
import subprocess
import sys

from . import agent, llm, report

TTY = sys.stdout.isatty()
C = {"ok": "32", "fail": "31", "fix": "33", "plan": "36", "end": "1"}


def paint(kind, text):
    return f"\033[{C[kind]}m{text}\033[0m" if TTY else text


def log(kind, obj, *rest):
    if kind == "plan":
        p = rest[0]
        print(paint("plan", f"[plan:{obj}] Python {p.python}, {len(p.steps)} setup step(s), {p.check.type} check: {p.check.cmd}"))
    elif kind == "ok":
        print(paint("ok", f"  ✓ {obj.target}: {obj.cmd}"))
    elif kind == "fail":
        d = obj.diagnosis or {}
        print(paint("fail", f"  ✗ {obj.target}: {obj.cmd}  [exit {obj.code}] -> {d.get('kind')} {d.get('detail', '')}"))
    elif kind == "fix":
        print(paint("fix", f"  ↻ fix: {obj.description}"))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="runcheck", description=__doc__)
    ap.add_argument("src", help="public GitHub/GitLab https URL, or a local directory")
    ap.add_argument("--out", help="output folder (default: runcheck-out/<repo>)")
    ap.add_argument("--llm", action="store_true", help="use an LLM for planning and unknown errors (needs ANTHROPIC_API_KEY or GEMINI_API_KEY)")
    ap.add_argument("--check", choices=["script", "web", "tests"], dest="type", help="override the success check type")
    ap.add_argument("--cmd", help="override the success check command")
    ap.add_argument("--expect", help="text the script must print")
    ap.add_argument("--port", type=int, help="web check port")
    ap.add_argument("--path", help="web check path, e.g. /health")
    ap.add_argument("--python", help="force a Python version, e.g. 3.10")
    ap.add_argument("--max-steps", type=int, default=30)
    ap.add_argument("--max-minutes", type=float, default=20)
    ap.add_argument("--timeout", type=int, default=180, help="per-command timeout, seconds")
    ap.add_argument("--keep", action="store_true", help="keep the temporary working copies")
    a = ap.parse_args(argv)

    if not shutil.which("docker"):
        sys.exit("runcheck: docker not found. Install Docker and start it.")
    if subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        sys.exit("runcheck: Docker is installed but not running. Start Docker Desktop and try again.")
    if a.llm and not llm.available():
        print("runcheck: --llm needs ANTHROPIC_API_KEY (pip install anthropic) or GEMINI_API_KEY (pip install google-genai); using rules only.")
    name = re.sub(r"\.git$", "", os.path.basename(a.src.rstrip("/"))) or "repo"
    out = a.out or os.path.join("runcheck-out", name)
    overrides = {k: getattr(a, k) for k in ("type", "cmd", "expect", "port", "path", "python")}

    try:
        r = agent.run(a.src, use_llm=a.llm, max_steps=a.max_steps, max_seconds=int(a.max_minutes * 60),
                      cmd_timeout=a.timeout, overrides=overrides, log=log)
    except ValueError as e:  # not a local folder or a supported https Git URL
        print(f"runcheck: {e}", file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as e:
        detail = (e.stderr or "").strip().splitlines()[-1:] if isinstance(e.stderr, str) else []
        print(f"runcheck: `{' '.join(map(str, e.cmd[:3]))}` failed{': ' + detail[0] if detail else ''}", file=sys.stderr)
        return 2
    report.write(r, out, a.src)
    if llm.last_error:
        print(f"note: {llm.last_error}")
    print(paint("end", f"\n{r.status}: {r.reason}  ({len(r.fixes)} fix(es), {r.seconds}s)"))
    print(f"report: {os.path.join(out, 'report.md')}")
    if not a.keep:
        shutil.rmtree(os.path.dirname(r.work), ignore_errors=True)
    return 0 if r.status == "VERIFIED" else 1


if __name__ == "__main__":
    sys.exit(main())
