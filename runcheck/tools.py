"""Host-side tools: clone, list/read files, PyPI lookup, import-name -> package-name map."""
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from functools import lru_cache
from pathlib import Path

SKIP_DIRS = {".git", ".venv", "venv", "env", "__pycache__", "node_modules", ".mypy_cache", ".pytest_cache"}

# Import names that differ from their PyPI package names.
IMPORT_TO_PKG = {
    "cv2": "opencv-python-headless", "PIL": "pillow", "sklearn": "scikit-learn", "skimage": "scikit-image",
    "yaml": "pyyaml", "bs4": "beautifulsoup4", "dotenv": "python-dotenv", "dateutil": "python-dateutil",
    "Crypto": "pycryptodome", "jwt": "PyJWT", "serial": "pyserial", "attr": "attrs", "OpenSSL": "pyOpenSSL",
    "magic": "python-magic", "docx": "python-docx", "pptx": "python-pptx", "fitz": "PyMuPDF",
    "telegram": "python-telegram-bot", "discord": "discord.py", "google.protobuf": "protobuf",
    "MySQLdb": "mysqlclient", "psycopg2": "psycopg2-binary", "Levenshtein": "python-Levenshtein",
    "multipart": "python-multipart", "jose": "python-jose", "socketio": "python-socketio",
    "engineio": "python-engineio", "slugify": "python-slugify", "gi": "PyGObject", "usb": "pyusb",
    "zmq": "pyzmq", "win32api": "pywin32", "Bio": "biopython", "nacl": "PyNaCl", "lxml": "lxml",
    "tensorflow": "tensorflow", "torch": "torch", "faiss": "faiss-cpu", "sentencepiece": "sentencepiece",
}
REPO_URL = re.compile(r"^https://(github\.com|gitlab\.com|bitbucket\.org)/[\w.-]+/[\w.-]+(\.git)?/?$")


def clone_repo(src: str, dest: str) -> str:
    """Copy a local repo or shallow-clone a public https Git URL into dest. Returns dest."""
    if os.path.isdir(src):
        shutil.copytree(src, dest, symlinks=True, ignore=shutil.ignore_patterns(*SKIP_DIRS))
    elif REPO_URL.match(src):
        subprocess.run(["git", "clone", "--depth", "1", "--quiet", src, dest], check=True, timeout=300,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        shutil.rmtree(os.path.join(dest, ".git"), ignore_errors=True)
    else:
        raise ValueError(f"not a local directory or a public GitHub/GitLab/Bitbucket https URL: {src}")
    drop_outside_links(dest)
    return dest


def drop_outside_links(root: str) -> list[str]:
    """Delete symlinks that point outside root, so a repo cannot pull host files (e.g. ~/.ssh) into the sandbox."""
    base, dropped = Path(root).resolve(), []
    for dirpath, dirnames, filenames in os.walk(root):
        for name in dirnames + filenames:
            path = Path(dirpath) / name
            if path.is_symlink() and not path.resolve().is_relative_to(base):
                path.unlink()
                dropped.append(str(path.relative_to(root)))
    return dropped


def list_files(root: str, limit: int = 2000) -> list[str]:
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for f in sorted(filenames):
            out.append(os.path.relpath(os.path.join(dirpath, f), root))
            if len(out) >= limit:
                return out
    return out


def read_text(path) -> str:
    """Decode a text file, honouring UTF-16 BOMs (what PowerShell's `pip freeze > requirements.txt` writes)."""
    data = Path(path).read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    return data.decode("utf-8-sig", errors="replace")


def read_file(root: str, rel: str, max_bytes: int = 100_000) -> str:
    path = (Path(root) / rel).resolve()
    if not path.is_relative_to(Path(root).resolve()):
        raise ValueError(f"path escapes repo: {rel}")
    return read_text(path)[:max_bytes] if path.is_file() else ""


def find_readme(root: str) -> str:
    for name in ("README.md", "README.rst", "README.txt", "README", "readme.md", "Readme.md"):
        if os.path.isfile(os.path.join(root, name)):
            return name
    return ""


@lru_cache(maxsize=256)
def pypi_info(pkg: str) -> dict | None:
    """PyPI JSON for a package, or None if it does not exist (or PyPI is unreachable)."""
    try:
        with urllib.request.urlopen(f"https://pypi.org/pypi/{pkg}/json", timeout=15) as r:
            return json.load(r)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None


def pypi_versions(pkg: str) -> list[str]:
    info = pypi_info(pkg)
    return list(info["releases"]) if info else []


def package_for_import(module: str) -> str:
    """Map an import name to the PyPI package to install."""
    parts = module.split(".")
    if parts[0] in ("google", "azure") and len(parts) >= 2:  # namespace packages: google.cloud.firestore
        tail = parts[1:3] if parts[:2] == ["google", "cloud"] and len(parts) > 2 else parts[1:2]
        return IMPORT_TO_PKG.get(".".join(parts[:2])) or "-".join([parts[0], *tail])
    return IMPORT_TO_PKG.get(module) or IMPORT_TO_PKG.get(parts[0]) or parts[0]
