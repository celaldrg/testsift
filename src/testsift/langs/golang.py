"""Go: package-level dependencies via ``go.mod`` module paths."""

from __future__ import annotations

import posixpath
import re
from collections import defaultdict
from typing import Iterable

from ..repo import Repo

_SINGLE = re.compile(r'(?m)^\s*import\s+(?:[\w.]+\s+)?"([^"]+)"')
_BLOCK = re.compile(r"(?ms)^\s*import\s*\((.*?)\)")
_QUOTED = re.compile(r'"([^"]+)"')
_MODULE = re.compile(r"(?m)^\s*module\s+(\S+)")


def imports(text: str) -> list[str]:
    out = _SINGLE.findall(text)
    for blk in _BLOCK.findall(text):
        for line in blk.splitlines():
            line = line.split("//")[0]
            m = _QUOTED.search(line)
            if m:
                out.append(m.group(1))
    return out


def resolve(repo: Repo) -> Iterable[tuple[str, str, str]]:
    modules: list[tuple[str, str]] = []
    for p in repo.nodes:
        if posixpath.basename(p) == "go.mod":
            m = _MODULE.search(repo.read(p) or "")
            if m:
                modules.append((m.group(1).strip('"'), posixpath.dirname(p)))
    modules.sort(key=lambda x: -len(x[0]))
    pkg_files: dict[str, list[str]] = defaultdict(list)
    go_files = repo.files_with_lang("go")
    for f in go_files:
        if not repo.nodes[f].is_test:
            pkg_files[posixpath.dirname(f)].append(f)
    for f in go_files:
        d = posixpath.dirname(f)
        for sib in pkg_files.get(d, ()):  # same package
            if sib != f:
                yield (f, sib, "import")
        text = repo.read(f) or ""
        done: set[str] = set()
        for imp in imports(text):
            for mod, mdir in modules:
                if imp == mod or imp.startswith(mod + "/"):
                    sub = imp[len(mod):].lstrip("/")
                    target_dir = posixpath.normpath(posixpath.join(mdir, sub)) if (mdir or sub) else ""
                    target_dir = "" if target_dir == "." else target_dir
                    if target_dir not in done:
                        done.add(target_dir)
                        for t in pkg_files.get(target_dir, ()):
                            if t != f:
                                yield (f, t, "import")
                    break
