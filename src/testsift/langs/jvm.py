"""Java / Kotlin: ``package`` + ``import`` resolution and same-package references."""

from __future__ import annotations

import posixpath
import re
from collections import defaultdict
from typing import Iterable

from ..repo import Repo

_PKG = re.compile(r"(?m)^\s*package\s+([\w.]+)")
_IMP = re.compile(r"(?m)^\s*import\s+(?:static\s+)?([\w.]+?)(\.\*)?\s*;?\s*(?:as\s+\w+)?\s*$")
_WORD = re.compile(r"[A-Za-z_]\w*")


def resolve(repo: Repo) -> Iterable[tuple[str, str, str]]:
    files = repo.files_with_lang("jvm")
    pkg_of: dict[str, str] = {}
    by_fqn: dict[str, list[str]] = defaultdict(list)
    by_pkg: dict[str, list[str]] = defaultdict(list)
    for f in files:
        m = _PKG.search(repo.read(f) or "")
        pkg = m.group(1) if m else ""
        pkg_of[f] = pkg
        stem = posixpath.splitext(posixpath.basename(f))[0]
        by_fqn[f"{pkg}.{stem}" if pkg else stem].append(f)
        by_pkg[pkg].append(f)
    for f in files:
        text = repo.read(f) or ""
        done: set[str] = set()

        def emit(t: str):
            if t != f and t not in done:
                done.add(t)
                return True
            return False

        for fqn, star in _IMP.findall(text):
            if star:
                for t in by_pkg.get(fqn, ()):
                    if emit(t):
                        yield (f, t, "import")
                continue
            parts = fqn.split(".")
            while parts:
                hit = by_fqn.get(".".join(parts))
                if hit:
                    for t in hit:
                        if emit(t):
                            yield (f, t, "import")
                    break
                parts.pop()
        words = set(_WORD.findall(text))
        for t in by_pkg.get(pkg_of[f], ()):
            stem = posixpath.splitext(posixpath.basename(t))[0]
            if stem in words and emit(t):
                yield (f, t, "import")
