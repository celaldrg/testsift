"""JavaScript / TypeScript: static imports, ``require``, dynamic ``import()``, mocks,
tsconfig ``paths``/``baseUrl`` aliases and workspace package names."""

from __future__ import annotations

import json
import posixpath
import re
from typing import Iterable

from ..repo import Repo

EXTS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts", ".json", ".vue", ".svelte")
_SWAP = {".js": (".ts", ".tsx"), ".jsx": (".tsx",), ".mjs": (".mts",), ".cjs": (".cts",)}

_PATTERNS = [
    re.compile(r"""\bimport\s+(?:type\s+)?(?:[\w*${}\s,]+?\s+from\s+)?["']([^"'\n]+)["']"""),
    re.compile(r"""\bexport\s+(?:type\s+)?[\w*${}\s,]+?\s+from\s+["']([^"'\n]+)["']"""),
    re.compile(r"""\b(?:require|import|require\.resolve)\s*\(\s*["']([^"'\n]+)["']\s*\)"""),
    re.compile(r"""\b(?:jest|vi)\.(?:mock|doMock|requireActual|importActual|unmock)\s*\(\s*["']([^"'\n]+)["']"""),
]
_BLOCK = re.compile(r"/\*.*?\*/", re.S)
_LINE = re.compile(r"^\s*//.*$", re.M)


def strip_comments(text: str) -> str:
    return _LINE.sub("", _BLOCK.sub(lambda m: "\n" * m.group(0).count("\n"), text))


def specifiers(text: str) -> list[str]:
    text = strip_comments(text)
    out: list[str] = []
    for p in _PATTERNS:
        out += p.findall(text)
    return out


def _loads_jsonc(text: str) -> dict:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r'(?m)^\s*//.*$', "", text)
    text = re.sub(r'(?<!:)//[^\n"]*$', "", text, flags=re.M)
    text = re.sub(r",(\s*[}\]])", r"\1", text)
    try:
        d = json.loads(text)
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}


class Resolver:
    def __init__(self, repo: Repo):
        self.files = set(repo.files_with_lang("js")) | {
            p for p in repo.nodes if p.endswith((".json", ".vue", ".svelte"))
        }
        self.tsconfigs: dict[str, tuple[str, list[tuple[str, list[str]]]]] = {}
        self.packages: dict[str, str] = {}
        for p in repo.nodes:
            base = posixpath.basename(p)
            if base.startswith("tsconfig") and base.endswith(".json"):
                co = _loads_jsonc(repo.read(p) or "").get("compilerOptions", {}) or {}
                d = posixpath.dirname(p)
                bu = co.get("baseUrl")
                base_dir = posixpath.normpath(posixpath.join(d, bu)) if bu is not None else None
                paths = []
                for pat, targets in (co.get("paths") or {}).items():
                    if isinstance(targets, list):
                        paths.append((pat, [t for t in targets if isinstance(t, str)]))
                if base == "tsconfig.json" or d not in self.tsconfigs:
                    self.tsconfigs[d] = (base_dir if base_dir is not None else (d if paths else None), paths)  # type: ignore[assignment]
            elif base == "package.json":
                try:
                    name = json.loads(repo.read(p) or "{}").get("name")
                except ValueError:
                    name = None
                if isinstance(name, str) and name:
                    self.packages[name] = posixpath.dirname(p)

    def _try(self, stem: str) -> str | None:
        stem = posixpath.normpath(stem)
        if stem in self.files:
            return stem
        root, ext = posixpath.splitext(stem)
        for alt in _SWAP.get(ext, ()):
            if root + alt in self.files:
                return root + alt
        for e in EXTS:
            if stem + e in self.files:
                return stem + e
        for e in EXTS:
            if f"{stem}/index{e}" in self.files:
                return f"{stem}/index{e}"
        return None

    def _tsconfig_for(self, importer: str):
        d = posixpath.dirname(importer)
        while True:
            if d in self.tsconfigs:
                return d, self.tsconfigs[d]
            if not d:
                return None
            d = posixpath.dirname(d)

    def resolve(self, importer: str, spec: str) -> str | None:
        if spec.startswith("."):
            return self._try(posixpath.join(posixpath.dirname(importer), spec))
        ts = self._tsconfig_for(importer)
        if ts:
            _, (base_dir, paths) = ts
            for pat, targets in paths:
                if "*" in pat:
                    pre, _, post = pat.partition("*")
                    if spec.startswith(pre) and spec.endswith(post) and len(spec) >= len(pre) + len(post):
                        mid = spec[len(pre): len(spec) - len(post) if post else len(spec)]
                        for t in targets:
                            r = self._try(posixpath.join(base_dir or "", t.replace("*", mid)))
                            if r:
                                return r
                elif spec == pat:
                    for t in targets:
                        r = self._try(posixpath.join(base_dir or "", t))
                        if r:
                            return r
            if base_dir is not None:
                r = self._try(posixpath.join(base_dir, spec))
                if r:
                    return r
        for name, d in self.packages.items():
            if spec == name or spec.startswith(name + "/"):
                sub = spec[len(name):].lstrip("/")
                if sub:
                    r = self._try(posixpath.join(d, sub)) or self._try(posixpath.join(d, "src", sub))
                else:
                    r = self._try(posixpath.join(d, "src/index")) or self._try(posixpath.join(d, "index"))
                if r:
                    return r
        return None


def resolve(repo: Repo) -> Iterable[tuple[str, str, str]]:
    rv = Resolver(repo)
    for f in repo.files_with_lang("js"):
        text = repo.read(f)
        if not text:
            continue
        seen: set[str] = set()
        for spec in specifiers(text):
            t = rv.resolve(f, spec)
            if t and t != f and t not in seen:
                seen.add(t)
                yield (f, t, "import")
