"""Rust: ``mod`` declarations and ``crate::`` / ``super::`` / ``<crate>::`` paths."""

from __future__ import annotations

import posixpath
import re
from typing import Iterable

from ..repo import Repo

_MOD = re.compile(r"(?m)^\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+(\w+)\s*;")
_PATH = re.compile(r"\b(crate|self|super|[A-Za-z_]\w*)((?:::\w+)+)")
_NAME = re.compile(r'(?ms)^\[package\].*?^name\s*=\s*"([^"]+)"')


def _crate_dir(repo: Repo, path: str) -> str | None:
    d = posixpath.dirname(path)
    while True:
        if (d + "/Cargo.toml" if d else "Cargo.toml") in repo.nodes:
            return d
        if not d:
            return None
        d = posixpath.dirname(d)


def resolve(repo: Repo) -> Iterable[tuple[str, str, str]]:
    rs = repo.files_with_lang("rust")
    fileset = set(rs)
    # module path (tuple) of each file within its crate root, and crate-root files
    modpath: dict[str, tuple[str, ...]] = {}
    crate_of: dict[str, str] = {}
    roots: dict[str, list[str]] = {}
    names: dict[str, str] = {}
    for p in repo.nodes:
        if posixpath.basename(p) == "Cargo.toml":
            m = _NAME.search(repo.read(p) or "")
            if m:
                names[m.group(1).replace("-", "_")] = posixpath.dirname(p)

    def j(*a: str) -> str:
        return posixpath.normpath(posixpath.join(*a)) if any(a) else ""

    for f in rs:
        cd = _crate_dir(repo, f)
        if cd is None:
            continue
        crate_of[f] = cd
        rel = f[len(cd) + 1:] if cd else f
        if rel in ("src/lib.rs", "src/main.rs") or (rel.startswith("src/bin/") and rel.count("/") == 2) \
                or (rel.startswith("tests/") and rel.count("/") == 1) or (rel.startswith(("examples/", "benches/")) and rel.count("/") == 1) \
                or rel == "build.rs":
            modpath[f] = ()
            roots.setdefault(cd, []).append(f)
    # walk mod declarations breadth-first from each root
    decl_children: dict[str, list[str]] = {}
    queue = list(modpath)
    while queue:
        f = queue.pop(0)
        cd = crate_of[f]
        base = posixpath.basename(f)
        stem = posixpath.splitext(base)[0]
        is_root_like = modpath[f] == () or base == "mod.rs"
        child_dir = posixpath.dirname(f) if is_root_like else posixpath.join(posixpath.dirname(f), stem)
        for name in _MOD.findall(repo.read(f) or ""):
            for cand in (j(child_dir, name + ".rs"), j(child_dir, name, "mod.rs")):
                if cand in fileset and cand not in modpath:
                    modpath[cand] = modpath[f] + (name,)
                    crate_of[cand] = cd
                    decl_children.setdefault(f, []).append(cand)
                    queue.append(cand)
                    break
    by_mod: dict[tuple[str, tuple[str, ...]], str] = {}
    for f, mp in modpath.items():
        if mp:  # a module file; roots are resolved via root_file
            by_mod.setdefault((crate_of[f], mp), f)

    def root_file(cd: str, prefer: str | None = None) -> str | None:
        rl = roots.get(cd, [])
        for r in rl:
            if r.endswith("src/lib.rs"):
                return r
        return rl[0] if rl else None

    for parent, kids in decl_children.items():
        for k in kids:
            yield (parent, k, "decl")
    for f in rs:
        text = repo.read(f)
        cd = crate_of.get(f)
        if not text or cd is None:
            continue
        here = modpath.get(f, ())
        done: set[str] = set()
        for head, rest in _PATH.findall(text):
            segs = rest.strip(":").split("::")
            target_crate, start = cd, ()
            if head == "crate":
                pass
            elif head == "self":
                start = here
            elif head == "super":
                start = here[:-1]
                while segs and segs[0] == "super":
                    start = start[:-1]
                    segs = segs[1:]
            elif head in names and names[head] != "":
                target_crate = names[head]
            elif head in names and names[head] == "" and head not in ("std", "core"):
                target_crate = ""
            else:
                continue
            cur, best = start, None
            for s in segs:
                nxt = cur + (s,)
                if (target_crate, nxt) in by_mod:
                    cur, best = nxt, by_mod[(target_crate, nxt)]
                else:
                    break
            if best is None:
                best = by_mod.get((target_crate, start)) if start else root_file(target_crate)
            if best and best != f and best not in done:
                done.add(best)
                yield (f, best, "import")
