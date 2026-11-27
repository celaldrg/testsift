"""Repository access: git plumbing, file inventory and test classification."""

from __future__ import annotations

import os
import posixpath
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import globs
from .config import Config

LANG_EXT = {
    ".py": "python",
    ".js": "js", ".jsx": "js", ".mjs": "js", ".cjs": "js",
    ".ts": "js", ".tsx": "js", ".mts": "js", ".cts": "js",
    ".go": "go",
    ".rs": "rust",
    ".java": "jvm", ".kt": "jvm", ".kts": "jvm",
}
SKIP_DIRS = {".git", "node_modules", "vendor", "target", "dist", "build", ".venv", "venv",
             "__pycache__", ".tox", ".mypy_cache", ".gradle", ".next", "site-packages"}
MAX_READ = 1_500_000


class GitError(Exception):
    pass


def run_git(root: Path, *args: str, check: bool = True) -> str:
    try:
        p = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
    except FileNotFoundError as e:
        raise GitError("git is not installed or not on PATH") from e
    if check and p.returncode != 0:
        raise GitError((p.stderr.strip() or f"git {' '.join(args)} failed"))
    return p.stdout


def find_root(start: Path) -> Path:
    try:
        out = run_git(start, "rev-parse", "--show-toplevel").strip()
    except GitError as e:
        raise GitError(f"{start} is not inside a git repository") from e
    return Path(out)


@dataclass(frozen=True)
class Node:
    path: str
    lang: str | None
    is_test: bool
    inline_test: bool = False  # Rust: unit tests live inside a source file

    @property
    def is_source(self) -> bool:
        return self.lang is not None and (not self.is_test or self.inline_test)


_JS_TEST = re.compile(r"\.(test|spec)\.[cm]?[jt]sx?$")
_JS_TEST_DIRS = {"__tests__", "test", "tests", "spec", "specs"}
_JS_SUPPORT_DIRS = {"fixtures", "fixture", "helpers", "__fixtures__", "__mocks__", "mocks", "snapshots",
                    "__snapshots__", "support", "utils", "node_modules", "types"}
_JVM_TEST = re.compile(r"(^Test[A-Z0-9]\w*|\w(Test|Tests|IT|ITCase|Spec)$)")


def classify(path: str, text_loader=None) -> Node:
    ext = posixpath.splitext(path)[1].lower()
    lang = LANG_EXT.get(ext)
    name = posixpath.basename(path)
    stem = posixpath.splitext(name)[0]
    parts = path.split("/")
    is_test = False
    inline = False
    if lang == "python":
        is_test = (stem.startswith("test_") or stem.endswith("_test") or name == "tests.py") and name != "conftest.py"
    elif lang == "js":
        dirs = parts[:-1]
        is_test = bool(_JS_TEST.search(name)) or (
            any(d in _JS_TEST_DIRS for d in dirs)
            and not any(d in _JS_SUPPORT_DIRS for d in dirs)
            and not re.search(r"helper|util|fixture|mock|setup|common|^index$|^_", stem, re.I)
            and not name.endswith((".d.ts", ".json"))
        )
    elif lang == "go":
        is_test = name.endswith("_test.go")
    elif lang == "rust":
        if len(parts) >= 2 and parts[-2] == "tests":
            is_test = True
        elif len(parts) >= 3 and parts[-3] == "tests" and name == "main.rs":
            is_test = True
        elif text_loader is not None:
            t = text_loader(path)
            if t and "#[cfg(test)]" in t:
                is_test = inline = True
    elif lang == "jvm":
        is_test = bool(_JVM_TEST.search(stem)) and (
            "/src/test/" in "/" + path or stem.endswith(("Test", "Tests", "IT", "ITCase", "Spec"))
            or stem.startswith("Test")
        )
    return Node(path, lang, is_test, inline)


class Repo:
    """A snapshot of the working tree's tracked (and untracked, unignored) files."""

    def __init__(self, root: Path, config: Config | None = None):
        self.root = root
        self.config = config or Config()
        self._text: dict[str, str | None] = {}
        self.nodes: dict[str, Node] = {}
        self._scan()

    # ------------------------------------------------------------------ files
    def _list_files(self) -> list[str]:
        try:
            out = run_git(self.root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
            files = [f for f in out.split("\0") if f]
        except GitError:
            files = []
            for dp, dns, fns in os.walk(self.root):
                dns[:] = [d for d in dns if d not in SKIP_DIRS]
                for fn in fns:
                    files.append(os.path.relpath(os.path.join(dp, fn), self.root).replace(os.sep, "/"))
        return [f for f in files if (self.root / f).is_file()]

    def _scan(self) -> None:
        cfg = self.config
        for f in self._list_files():
            if any(seg in SKIP_DIRS for seg in f.split("/")[:-1]):
                continue
            if cfg.exclude and globs.match_any(cfg.exclude, f):
                continue
            node = classify(f, self.read)
            if not node.is_test and cfg.test_globs and globs.match_any(cfg.test_globs, f):
                node = Node(f, node.lang or _guess_lang(f), True, False)
            self.nodes[f] = node

    # --------------------------------------------------------------- accessors
    def read(self, path: str) -> str | None:
        if path in self._text:
            return self._text[path]
        try:
            p = self.root / path
            if p.stat().st_size > MAX_READ:
                self._text[path] = None
            else:
                self._text[path] = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            self._text[path] = None
        return self._text[path]

    @property
    def tests(self) -> list[str]:
        return sorted(p for p, n in self.nodes.items() if n.is_test)

    def has(self, path: str) -> bool:
        return path in self.nodes

    def files_with_lang(self, lang: str) -> list[str]:
        return [p for p, n in self.nodes.items() if n.lang == lang]


def _guess_lang(path: str) -> str | None:
    return LANG_EXT.get(posixpath.splitext(path)[1].lower())


# ------------------------------------------------------------------- git diff
def default_base(root: Path) -> str:
    for ref in ("origin/main", "origin/master", "main", "master"):
        if run_git(root, "rev-parse", "--verify", "--quiet", ref + "^{commit}", check=False).strip():
            return ref
    raise GitError("could not find origin/main, origin/master, main or master; pass --base REF")


def merge_base(root: Path, ref: str) -> str:
    if not run_git(root, "rev-parse", "--verify", "--quiet", ref + "^{commit}", check=False).strip():
        raise GitError(f"unknown git ref: {ref}")
    mb = run_git(root, "merge-base", ref, "HEAD", check=False).strip()
    return mb or run_git(root, "rev-parse", ref).strip()


def changed_since(root: Path, base: str, include_worktree: bool = True) -> dict[str, str]:
    """Return ``{path: status}`` (A/M/D/R...) for files changed since ``base``."""
    out: dict[str, str] = {}
    args = ["diff", "--name-status", "-z", "--no-renames", base]
    if not include_worktree:
        args = ["diff", "--name-status", "-z", "--no-renames", base, "HEAD"]
    parts = run_git(root, *args).split("\0")
    i = 0
    while i + 1 < len(parts):
        st, path = parts[i], parts[i + 1]
        if st:
            out[path] = st[0]
        i += 2
    if include_worktree:
        for f in run_git(root, "ls-files", "-z", "--others", "--exclude-standard").split("\0"):
            if f:
                out.setdefault(f, "A")
    return out


def staged_changes(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    parts = run_git(root, "diff", "--cached", "--name-status", "-z", "--no-renames").split("\0")
    i = 0
    while i + 1 < len(parts):
        if parts[i]:
            out[parts[i + 1]] = parts[i][0]
        i += 2
    return out
