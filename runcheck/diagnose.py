"""Rule-based error classifier: command output + exit code -> one decision-branch kind."""
import re
import sys
from dataclasses import dataclass

from .sandbox import Result

EXPECT_MISSING = "[runcheck] expected output not found:"  # written by checks.run_check

FIXABLE = {"MISSING_MODULE", "MISSING_COMMAND", "BAD_PIN", "VERSION_CONFLICT", "WRONG_PYTHON", "MISSING_FILE"}
STOP = {"NEEDS_SECRET", "NEEDS_GPU", "HARDCODED_PATH", "NEEDS_INPUT", "HANG", "DENIED", "OOM", "OUTPUT_MISMATCH", "TEST_FAILURES", "UNKNOWN"}
KINDS = FIXABLE | STOP
SECRET_NAME = r"[A-Z0-9_]*(?:API_KEY|_KEY|TOKEN|SECRET|PASSWORD)[A-Z0-9_]*"


@dataclass
class Diagnosis:
    kind: str
    detail: str = ""
    evidence: str = ""

    @property
    def signature(self):
        return (self.kind, self.detail)


def _line(out: str, m: re.Match) -> str:
    start = out.rfind("\n", 0, m.start()) + 1
    end = out.find("\n", m.end())
    return out[start:end if end != -1 else None].strip()[:300]


def diagnose(res: Result, check_type: str | None = None) -> Diagnosis:
    out = res.output
    if res.denied:
        return Diagnosis("DENIED", res.denied)
    if res.timed_out:
        return Diagnosis("HANG", res.cmd)
    if "out of memory" in out:
        return Diagnosis("OOM", res.cmd)

    rules = [
        ("NEEDS_SECRET", rf"KeyError: '({SECRET_NAME})'"),
        ("NEEDS_SECRET", rf"\b({SECRET_NAME})\b[^\n]{{0,60}}(?:not set|is not set|missing|must be set|required|environment variable)"),
        ("NEEDS_SECRET", r"(api_key client option must be set|Incorrect API key|AuthenticationError|invalid_api_key)"),
        ("NEEDS_SECRET", r"No such file or directory: '([^']*\.env)'"),
        ("NEEDS_SECRET", r"(DefaultCredentialsError|Could not automatically determine credentials)"),
        ("NEEDS_GPU", r"(No CUDA GPUs are available|Torch not compiled with CUDA|CUDA (?:driver|device|is not available)[^\n]*"
                      r"|nvidia-smi[^\n]*not found|GPU[^\n]{0,40}(?:required|not available|not found))"),
        # A path on the author's own machine: the data is not in the repo, so no file rename can fix it.
        ("HARDCODED_PATH", r"No such file or directory: '((?:/Users/|/home/|[A-Za-z]:\\\\|~/)[^']+)'"),
        ("NEEDS_INPUT", r"EOFError: EOF when reading a line|getpass[^\n]*(?:Warning|EOF)"),
        ("MISSING_MODULE", r"No module named '([\w.]+)'"),
        ("WRONG_PYTHON", r"requires a different Python|Requires-Python [^\n]*"),
        ("BAD_PIN", r"No matching distribution found for ([^\s]+)"),
        ("BAD_PIN", r"Could not find a version that satisfies the requirement ([^\s]+)"),
        ("BAD_PIN", r"Failed (?:to )?build(?:ing wheel for)? ([\w.\-]+)"),
        ("VERSION_CONFLICT", r"ResolutionImpossible|conflicting dependencies"),
        ("MISSING_FILE", r"Could not open requirements file: [^\n]*No such file or directory: '([^']+)'"),
        ("MISSING_FILE", r"can't open file '(?:/work/)?([^']+)'"),
        ("MISSING_FILE", r"ERROR: file or directory not found: (\S+)"),
        ("MISSING_FILE", r"FileNotFoundError: \[Errno 2\] No such file or directory: '([^']+)'"),
        ("MISSING_COMMAND", r"(?:bash: )?(?:line \d+: )?([\w.\-]+): command not found"),
    ]
    for kind, pattern in rules:
        m = re.search(pattern, out)
        if m:
            detail = m.group(1) if m.groups() else m.group(0)
            if kind == "MISSING_MODULE":  # `from google.cloud import firestore` only reports 'google'
                full = re.search(rf"^\s*(?:from\s+({re.escape(detail)}(?:\.\w+)*)\s+import\s+(\w+)|import\s+({re.escape(detail)}(?:\.\w+)+))",
                                 out, re.M)
                if full:
                    detail = full.group(3) or (f"{full.group(1)}.{full.group(2)}" if full.group(1) != detail else detail)
            if kind == "VERSION_CONFLICT":
                detail = ",".join(sorted(set(re.findall(r"The user requested ([\w.\-]+)", out))))
            return Diagnosis(kind, detail, _line(out, m))

    m = re.search(r"cannot import name '(\w+)' from '(\w+)'|module '(\w+)' has no attribute '(\w+)'", out)
    if m:
        mod = m.group(2) or m.group(3)
        if mod in sys.stdlib_module_names:  # stdlib API missing -> the Python version is wrong
            return Diagnosis("WRONG_PYTHON", f"{mod}.{m.group(1) or m.group(4)}", _line(out, m))

    if check_type == "tests" and re.search(r"\b\d+ failed\b", out):
        return Diagnosis("TEST_FAILURES", "", _line(out, re.search(r"\b\d+ failed\b", out)))
    if EXPECT_MISSING in out:
        return Diagnosis("OUTPUT_MISMATCH", out.rsplit(":", 1)[-1].strip())
    last = next((l for l in reversed(out.strip().splitlines()) if l.strip()), "")
    return Diagnosis("UNKNOWN", "", last[:300])
