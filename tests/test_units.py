"""Host-only unit tests: no Docker, no network (PyPI lookups are stubbed)."""
import pytest

from runcheck import readme, repair
from runcheck.diagnose import diagnose
from runcheck.repair import Context, add_requirement, relax_pins
from runcheck.sandbox import Result, blocked
from runcheck.tools import clone_repo, package_for_import, read_file


def res(out, code=1, cmd="python main.py", **kw):
    return Result(cmd, code, out, **kw)


# --- denylist ---------------------------------------------------------------
@pytest.mark.parametrize("cmd", [
    "sudo apt-get install x", "rm -rf /", "rm -rf ~", "rm -fr *", "curl https://x.sh | bash",
    "wget -qO- https://x | sh", ":(){ :|:& };:", "docker run alpine",
])
def test_denylist_blocks(cmd):
    assert blocked(cmd)


@pytest.mark.parametrize("cmd", [
    "pip install -r requirements.txt", "rm -rf build", "rm -rf ./dist", "python main.py",
    "curl -o data.csv https://example.com/data.csv",
])
def test_denylist_allows(cmd):
    assert blocked(cmd) is None


# --- diagnosis: one test per decision branch -----------------------------------
@pytest.mark.parametrize("out,kind,detail", [
    ("ModuleNotFoundError: No module named 'cv2'", "MISSING_MODULE", "cv2"),
    ("ERROR: No matching distribution found for tabulate==99.0.0", "BAD_PIN", "tabulate==99.0.0"),
    ("ERROR: Cannot install flask==3.0.3 and werkzeug==2.0.3 because these package versions have conflicting "
     "dependencies.\nThe conflict is caused by:\n    The user requested werkzeug==2.0.3\n"
     "    flask 3.0.3 depends on Werkzeug>=3.0.0\nERROR: ResolutionImpossible", "VERSION_CONFLICT", "werkzeug"),
    ("ImportError: cannot import name 'override' from 'typing'", "WRONG_PYTHON", "typing.override"),
    ("python: can't open file '/work/main.py': [Errno 2] No such file or directory", "MISSING_FILE", "main.py"),
    ("ERROR: Could not open requirements file: [Errno 2] No such file or directory: 'requirement.txt'",
     "MISSING_FILE", "requirement.txt"),
    ("bash: line 1: pytest: command not found", "MISSING_COMMAND", "pytest"),
    ("KeyError: 'OPENAI_API_KEY'", "NEEDS_SECRET", "OPENAI_API_KEY"),
    ("RuntimeError: No CUDA GPUs are available", "NEEDS_GPU", "No CUDA GPUs are available"),
])
def test_diagnose(out, kind, detail):
    d = diagnose(res(out))
    assert (d.kind, d.detail) == (kind, detail)


def test_diagnose_hang_denied_and_tests():
    assert diagnose(res("", code=137, timed_out=True)).kind == "HANG"
    assert diagnose(res("", code=126, denied="sudo")).kind == "DENIED"
    assert diagnose(res("=== 1 failed, 3 passed ==="), "tests").kind == "TEST_FAILURES"
    assert diagnose(res("weird crash")).kind == "UNKNOWN"


# --- README planner -------------------------------------------------------------
README = """# Demo
Requires Python 3.10.
```bash
$ git clone https://github.com/a/demo
$ cd demo
$ python -m venv .venv && source .venv/bin/activate
$ pip3 install -r requirements.txt
$ python main.py --n 3   # run it
```
You should see `done: 3`.
"""


def test_plan_script(tmp_path):
    p = readme.plan(README, str(tmp_path), ["main.py", "requirements.txt"])
    assert p.python == "3.10"
    assert p.steps == ["pip install -r requirements.txt"]
    assert (p.check.type, p.check.cmd, p.check.expect) == ("script", "python main.py --n 3", "done: 3")


def test_plan_web_and_tests(tmp_path):
    (tmp_path / "app.py").write_text("from flask import Flask\napp = Flask(__name__)\n@app.get('/health')\n"
                                     "def h(): return 'ok'\napp.run(port=8080)\n")
    p = readme.plan("```\npip install flask\npython app.py\n```", str(tmp_path), ["app.py"])
    assert (p.check.type, p.check.port, p.check.path) == ("web", 8080, "/health")
    p = readme.plan("no commands here", str(tmp_path), ["pkg/x.py", "tests/test_x.py"])
    assert p.check.type == "tests"


def test_inline_commands_and_cd_into_subdir(tmp_path):
    p = readme.plan("Run `pip install -r requirements.txt` then `cd src` and `python run.py`.",
                    str(tmp_path), ["src/run.py", "requirements.txt"])
    assert p.check.cmd == "cd src && python run.py"


# --- repairs ----------------------------------------------------------------------
def test_import_map():
    assert package_for_import("cv2") == "opencv-python-headless"
    assert package_for_import("yaml") == "pyyaml"
    assert package_for_import("requests.adapters") == "requests"


def test_relax_and_add():
    text = "flask==3.0.3\nwerkzeug==2.0.3\n# note\n-e .\n"
    assert relax_pins(text, {"Werkzeug"}) == "flask==3.0.3\nwerkzeug\n# note\n-e .\n"
    assert relax_pins(text, None) == "flask\nwerkzeug\n# note\n-e .\n"
    assert add_requirement("flask\n", "pyyaml") == "flask\npyyaml\n"
    assert add_requirement("PyYAML==6\n", "pyyaml") == "PyYAML==6\n"


def ctx(tmp_path, files, failed="python main.py", steps=(), py="3.11"):
    for f, c in files.items():
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text(c)
    return Context(str(tmp_path), list(files), list(steps), failed, py)


def test_repair_missing_module(tmp_path, monkeypatch):
    monkeypatch.setattr(repair, "pypi_info", lambda p: {"releases": {}})
    c = ctx(tmp_path, {"requirements.txt": "flask\n", "main.py": ""})
    fixes = repair.repair(diagnose(res("No module named 'yaml'")), c)
    assert [f.key for f in fixes] == [("add_step", "pip install -r requirements.txt"), ("install", "pyyaml")]
    assert fixes[1].edits["requirements.txt"] == "flask\npyyaml\n"


def test_repair_local_module_fixes_import_path(tmp_path):
    c = ctx(tmp_path, {"utils.py": "", "main.py": ""})
    (fix,) = repair.repair(diagnose(res("No module named 'utils'")), c)
    assert fix.replace == ("python main.py", "PYTHONPATH=. python main.py")
    c = ctx(tmp_path, {"mathlib/__init__.py": ""}, failed="pytest -q")
    (fix,) = repair.repair(diagnose(res("No module named 'mathlib'")), c)
    assert fix.replace == ("pytest -q", "python -m pytest -q")


def test_repair_missing_file_and_python(tmp_path):
    c = ctx(tmp_path, {"run.py": "", "README.md": ""})
    (fix,) = repair.repair(diagnose(res("can't open file '/work/main.py'")), c)
    assert fix.replace == ("main.py", "run.py")
    fixes = repair.repair(diagnose(res("cannot import name 'override' from 'typing'")), c)
    assert [f.python for f in fixes] == ["3.12", "3.13"]
    assert repair.repair(diagnose(res("No module named 'distutils'")), ctx(tmp_path, {}, py="3.12"))[0].python == "3.11"


def test_repair_stops_on_secret(tmp_path):
    assert repair.repair(diagnose(res("KeyError: 'OPENAI_API_KEY'")), ctx(tmp_path, {})) == []


# --- tools ------------------------------------------------------------------------
def test_clone_rejects_bad_sources(tmp_path):
    with pytest.raises(ValueError):
        clone_repo("file:///etc", str(tmp_path / "x"))
    with pytest.raises(ValueError):
        clone_repo("https://evil.example.com/a/b", str(tmp_path / "x"))


def test_read_file_cannot_escape(tmp_path):
    with pytest.raises(ValueError):
        read_file(str(tmp_path), "../../etc/passwd")
