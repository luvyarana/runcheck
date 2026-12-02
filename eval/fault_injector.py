"""Build controlled-breakage repos from three clean templates.

python -m eval.fault_injector            # writes eval/cases/<case>/
Each case has a known fault and a known right answer: "fix" (should end VERIFIED) or "stop" (should STOP
with the given diagnosis instead of looping).
"""
import os
import shutil

SCRIPT = {
    "README.md": """# Word Stats

Counts words in a small YAML file and prints a table.

## Setup

Python 3.11

```bash
git clone https://github.com/example/word-stats
cd word-stats
pip install -r requirements.txt
python main.py
```

You should see `TOTAL 9 words`.
""",
    "requirements.txt": "pyyaml==6.0.2\ntabulate==0.9.0\n",
    "main.py": """import yaml
from tabulate import tabulate

data = yaml.safe_load(open("data.yaml"))
rows = [(s, len(s.split())) for s in data["sentences"]]
print(tabulate(rows, headers=["sentence", "words"]))
print(f"TOTAL {sum(n for _, n in rows)} words")
""",
    "data.yaml": "sentences:\n  - the quick brown fox\n  - jumps over\n  - the lazy dog\n",
}

WEB = {
    "README.md": """# Notes API

A tiny Flask service.

## Run it

```bash
pip install -r requirements.txt
python app.py
```

Then open http://localhost:5000/health - it returns `{"status": "ok"}`.
""",
    "requirements.txt": "flask==3.0.3\n",
    "app.py": """from flask import Flask, jsonify

app = Flask(__name__)
NOTES = []


@app.get("/health")
def health():
    return jsonify(status="ok")


@app.get("/notes")
def notes():
    return jsonify(NOTES)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
""",
}

TESTS = {
    "README.md": """# mathlib

Small math helpers.

## Development

```bash
pip install -r requirements.txt
pytest
```
""",
    "requirements.txt": "pytest==8.3.3\n",
    "conftest.py": "# puts the repo root on sys.path for pytest\n",
    "mathlib/__init__.py": """def mean(xs):
    return sum(xs) / len(xs)


def clamp(x, lo, hi):
    return max(lo, min(hi, x))
""",
    "tests/test_mathlib.py": """from mathlib import clamp, mean


def test_mean():
    assert mean([1, 2, 3]) == 2


def test_clamp():
    assert clamp(5, 0, 3) == 3
""",
}


def _edit(files, path, old, new):
    assert old in files[path], (path, old)
    files[path] = files[path].replace(old, new)


def _rename(files, old, new):
    files[new] = files.pop(old)


# name -> (template, mutation, expected outcome, expected stop diagnosis, description)
CASES = {
    "clean_script": (SCRIPT, lambda f: None, "fix", None, "control: nothing broken"),
    "clean_web": (WEB, lambda f: None, "fix", None, "control: nothing broken"),
    "clean_tests": (TESTS, lambda f: None, "fix", None, "control: nothing broken"),
    "local_import": (TESTS, lambda f: f.pop("conftest.py"), "fix", None,
                     "pytest cannot import the local package (no conftest.py)"),
    "missing_dep": (SCRIPT, lambda f: _edit(f, "requirements.txt", "tabulate==0.9.0\n", ""), "fix", None,
                    "tabulate missing from requirements.txt"),
    "import_alias": (SCRIPT, lambda f: _edit(f, "requirements.txt", "pyyaml==6.0.2\n", ""), "fix", None,
                     "`import yaml` but package pyyaml missing"),
    "bad_pin": (SCRIPT, lambda f: _edit(f, "requirements.txt", "tabulate==0.9.0", "tabulate==99.0.0"), "fix", None,
                "pinned version does not exist"),
    "renamed_file": (SCRIPT, lambda f: _rename(f, "main.py", "run.py"), "fix", None,
                     "README runs main.py, file is run.py"),
    "wrong_req_name": (SCRIPT, lambda f: _edit(f, "README.md", "-r requirements.txt", "-r requirement.txt"), "fix", None,
                       "README installs requirement.txt (typo)"),
    "multi_fault": (SCRIPT, lambda f: (_edit(f, "requirements.txt", "tabulate==0.9.0\n", ""), _rename(f, "main.py", "run.py")),
                    "fix", None, "missing dependency + renamed entry file"),
    "conflict": (WEB, lambda f: _edit(f, "requirements.txt", "flask==3.0.3\n", "flask==3.0.3\nwerkzeug==2.0.3\n"),
                 "fix", None, "flask 3 pinned with werkzeug 2"),
    "web_missing_install": (WEB, lambda f: _edit(f, "README.md", "pip install -r requirements.txt\n", ""), "fix", None,
                            "README never installs requirements"),
    "wrong_python": (TESTS, lambda f: _edit(f, "mathlib/__init__.py", "def mean", "from typing import override  # 3.12+\n\n\ndef mean"),
                     "fix", None, "code needs Python 3.12, README does not say so"),
    "missing_test_tool": (TESTS, lambda f: _edit(f, "requirements.txt", "pytest==8.3.3\n", ""), "fix", None,
                          "README runs pytest, pytest not installed"),
    "needs_secret": (SCRIPT, lambda f: _edit(f, "main.py", "import yaml\n", "import os\nimport yaml\n\nKEY = os.environ[\"OPENAI_API_KEY\"]\n"),
                     "stop", "NEEDS_SECRET", "needs an API key"),
    "needs_gpu": (SCRIPT, lambda f: _edit(f, "main.py", "import yaml\n",
                  "import shutil\nimport yaml\n\nif not shutil.which('nvidia-smi'):\n    raise RuntimeError('No CUDA GPUs are available')\n"),
                  "stop", "NEEDS_GPU", "needs a CUDA GPU"),
    "hang": (SCRIPT, lambda f: _edit(f, "main.py", "import yaml\n", "import time\nimport yaml\n\nwhile True:\n    time.sleep(1)  # waits for a device that never comes\n"),
             "stop", "HANG", "run command never exits"),
}


def build(out_dir: str = os.path.join(os.path.dirname(__file__), "cases")) -> dict:
    shutil.rmtree(out_dir, ignore_errors=True)
    for name, (template, mutate, *_rest) in CASES.items():
        files = dict(template)
        mutate(files)
        for rel, content in files.items():
            path = os.path.join(out_dir, name, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w").write(content)
    return {n: os.path.join(out_dir, n) for n in CASES}


if __name__ == "__main__":
    for n, p in build().items():
        print(f"{n:22} {CASES[n][2]:5} {CASES[n][4]}")
