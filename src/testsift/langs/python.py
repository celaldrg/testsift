"""Python: ``ast``-based import extraction, resolved against the repo's own modules."""

from __future__ import annotations

import ast
import posixpath
import re
from collections import defaultdict
from typing import Iterable

from ..repo import Repo

_FALLBACK = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import\s+([\w*, ]+)|import\s+([\w., ]+))", re.M)


class ModuleIndex:
    def __init__(self, files: list[str]):
        self.by_mod: dict[str, set[str]] = defaultdict(set)
        self.fileset = set(files)
        for f in files:
            parts = f[:-3].split("/")
            if parts[-1] == "__init__":
                parts = parts[:-1]
            for i in range(len(parts)):
                self.by_mod[".".join(parts[i:])].add(f)

    def lookup(self, dotted: str, importer: str) -> list[str]:
        cands = self.by_mod.get(dotted)
        if not cands:
            return []
        if len(cands) == 1:
            return list(cands)
        best, top = [], -1
        for c in sorted(cands):
            a, b = posixpath.dirname(c).split("/"), posixpath.dirname(importer).split("/")
            score = 0
            for x, y in zip(a, b):
                if x != y or not x:
                    break
                score += 1
            if score > top:
                best, top = [c], score
            elif score == top:
                best.append(c)
        return best

    def resolve(self, dotted: str, importer: str, exact: bool = False) -> list[str]:
        parts = dotted.split(".")
        while parts:
            got = self.lookup(".".join(parts), importer)
            if got or exact:
                return got
            parts.pop()
        return []


def _extract(text: str) -> list[tuple[int, str | None, list[str]]]:
    """Return ``(level, module, names)`` tuples. ``module`` None means ``from . import``."""
    out: list[tuple[int, str | None, list[str]]] = []
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        for m in _FALLBACK.finditer(text):
            if m.group(3):
                for part in m.group(3).split(","):
                    name = part.strip().split(" as ")[0].strip()
                    if name:
                        out.append((0, name, []))
            else:
                out.append((0, m.group(1), [n.strip() for n in m.group(2).split(",") if n.strip()]))
        return out
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                out.append((0, a.name, []))
        elif isinstance(node, ast.ImportFrom):
            out.append((node.level or 0, node.module, [a.name for a in node.names]))
        elif isinstance(node, ast.Call):
            # importlib.import_module("pkg.mod") / __import__("pkg.mod") with a literal
            f = node.func
            fname = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            if fname in ("import_module", "__import__") and node.args:
                a0 = node.args[0]
                if isinstance(a0, ast.Constant) and isinstance(a0.value, str):
                    out.append((0, a0.value, []))
    return out


def resolve(repo: Repo) -> Iterable[tuple[str, str, str]]:
    files = repo.files_with_lang("python")
    idx = ModuleIndex(files)
    for f in files:
        text = repo.read(f)
        if not text:
            continue
        here = posixpath.dirname(f)
        seen: set[tuple[str, str]] = set()

        def emit(dst: str, kind: str = "import"):
            if dst != f and (dst, kind) not in seen:
                seen.add((dst, kind))
                return True
            return False

        for level, module, names in _extract(text):
            targets: list[str] = []
            if level:
                base = here
                for _ in range(level - 1):
                    base = posixpath.dirname(base)
                prefix = (base + "/" if base else "")
                mod_path = prefix + (module.replace(".", "/") if module else "")
                mod_path = mod_path.rstrip("/")
                for cand in (mod_path + ".py", mod_path + "/__init__.py"):
                    if cand in idx.fileset:
                        targets.append(cand)
                if base + "/__init__.py" in idx.fileset or (not base and "__init__.py" in idx.fileset):
                    targets.append((base + "/" if base else "") + "__init__.py")
                for n in names:
                    for cand in (f"{mod_path}/{n}.py" if mod_path else f"{n}.py",
                                 f"{mod_path}/{n}/__init__.py" if mod_path else f"{n}/__init__.py"):
                        if cand in idx.fileset:
                            targets.append(cand)
            else:
                if not module:
                    continue
                targets += idx.resolve(module, f)
                for n in names:
                    if n != "*":
                        targets += idx.resolve(f"{module}.{n}", f, exact=True)
            for t in targets:
                if emit(t):
                    yield (f, t, "import")
                # importing a module implicitly executes its parent packages
                d = posixpath.dirname(t)
                while d:
                    init = d + "/__init__.py"
                    if init in idx.fileset and init != f and emit(init, "pkg"):
                        yield (f, init, "pkg")
                    d = posixpath.dirname(d)
