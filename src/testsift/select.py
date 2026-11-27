"""Selection engine: combine static reachability, naming, fixtures and history."""

from __future__ import annotations

import posixpath
import re
from collections import defaultdict
from dataclasses import dataclass, field

from . import globs
from .cochange import CoChange
from .config import Config
from .graph import Graph
from .repo import Repo

GENERIC_STEMS = {"index", "main", "mod", "__init__", "init", "lib", "utils", "util", "helpers", "types", "common", "base", "app"}
PRIORITY = ["changed", "trigger", "static", "reference", "naming", "cochange", "fallback"]


@dataclass
class Reason:
    kind: str
    detail: str = ""
    chain: list[str] = field(default_factory=list)
    score: float = 1.0

    def to_dict(self) -> dict:
        d = {"kind": self.kind}
        if self.detail:
            d["detail"] = self.detail
        if self.chain:
            d["chain"] = self.chain
        return d


@dataclass
class Selection:
    tests: dict[str, list[Reason]]
    total_tests: int
    changed: list[str]
    ignored: list[str]
    unmapped: list[str]
    safety: str
    triggers: list[str]

    @property
    def selected(self) -> list[str]:
        return sorted(self.tests)

    def primary(self, test: str) -> Reason:
        rs = self.tests[test]
        return min(rs, key=lambda r: (PRIORITY.index(r.kind), len(r.chain)))


def norm_test_stem(stem: str) -> str:
    s = stem
    s = re.sub(r"\.(test|spec)$", "", s, flags=re.I)
    s = re.sub(r"^(test_|test(?=[A-Z]))", "", s)
    s = re.sub(r"(_test|_tests|Tests?|ITCase|IT|Spec|_spec)$", "", s)
    return re.sub(r"[^a-z0-9]", "", s.lower())


def norm_src_stem(stem: str) -> str:
    return re.sub(r"[^a-z0-9]", "", stem.lower())


class Selector:
    def __init__(self, repo: Repo, graph: Graph, cochange: CoChange | None, config: Config | None = None):
        self.repo = repo
        self.graph = graph
        self.cochange = cochange
        self.cfg = config or repo.config
        self._by_name: dict[tuple[str, str], list[str]] = defaultdict(list)
        for t in repo.tests:
            n = repo.nodes[t]
            if n.lang:
                self._by_name[(n.lang, norm_test_stem(posixpath.splitext(posixpath.basename(t))[0]))].append(t)
        self._ref_cache: dict[str, dict[str, set[str]]] | None = None

    # --------------------------------------------------------------- helpers
    def _naming(self, src: str) -> list[str]:
        n = self.repo.nodes.get(src)
        lang = n.lang if n else None
        if not lang:
            return []
        stem = posixpath.splitext(posixpath.basename(src))[0]
        key = norm_src_stem(stem)
        hits = list(self._by_name.get((lang, key), ()))
        if stem.lower() in GENERIC_STEMS:
            parent = posixpath.basename(posixpath.dirname(src))
            d = posixpath.dirname(src)
            hits = [t for t in hits if posixpath.dirname(t) == d]
            hits += [t for t in self._by_name.get((lang, norm_src_stem(parent)), ()) if t not in hits]
            if stem.lower() != "index" and not hits:
                hits = []
        elif len(key) < 3:
            hits = []
        return hits

    def _references(self, tokens: dict[str, str]) -> dict[str, list[str]]:
        """Map token -> files (sources/tests) whose text mentions it as a whole word."""
        if not tokens:
            return {}
        rx = re.compile(r"(?<![\w-])(" + "|".join(re.escape(t) for t in sorted(tokens, key=len, reverse=True)) + r")(?![\w-])")
        found: dict[str, list[str]] = defaultdict(list)
        for p, n in self.repo.nodes.items():
            if n.lang is None and not p.endswith((".json", ".yml", ".yaml", ".toml", ".sh")):
                continue
            text = self.repo.read(p)
            if not text:
                continue
            for m in set(rx.findall(text)):
                found[m].append(p)
        return found

    def _in_scope(self, scope: str) -> list[str]:
        return [t for t in self.repo.tests if not scope or t.startswith(scope + "/")]

    # ------------------------------------------------------------- selection
    def select(self, changed: dict[str, str], safety: str | None = None, max_depth: int | None = None) -> Selection:
        cfg = self.cfg
        safety = safety or cfg.safety
        repo = self.repo
        tests: dict[str, list[Reason]] = defaultdict(list)
        ignored: list[str] = []
        unmapped: list[str] = []
        triggers: list[str] = []
        seeds: list[str] = []
        ghosts: dict[str, str] = {}  # reference token -> changed path
        src_changed: list[str] = []

        for path, status in sorted(changed.items()):
            if globs.match_any(cfg.exclude, path):
                ignored.append(path)
                continue
            if globs.match_any(cfg.triggers, path):
                triggers.append(path)
                scope = "" if "/" in "".join(p for p in cfg.triggers if globs.match(p, path)) else posixpath.dirname(path)
                for t in self._in_scope(scope):
                    tests[t].append(Reason("trigger", path))
                if not repo.has(path) or repo.nodes[path].lang is None:
                    continue
            if globs.match_any(cfg.ignore, path) and not (path in repo.nodes and repo.nodes[path].is_test):
                ignored.append(path)
                continue
            node = repo.nodes.get(path)
            if node is None:
                if status == "D":
                    stem = posixpath.splitext(posixpath.basename(path))[0]
                    if len(stem) >= 3:
                        ghosts[stem] = path
                    src_changed.append(path)
                continue
            if node.is_test and status != "D":
                tests[path].append(Reason("changed", "test file changed"))
            if node.is_test and not node.inline_test:
                continue
            seeds.append(path)
            if node.lang is None:  # data / fixture: find who mentions it
                if len(posixpath.basename(path)) >= 3:
                    ghosts[posixpath.basename(path)] = path
            src_changed.append(path)

        reach = self.graph.reach(seeds)
        for t in repo.tests:
            if t in reach.dist and reach.dist[t] > 0:
                chain = reach.chain(t)
                tests[t].append(Reason("static", f"depth {reach.dist[t]}", chain))
            elif t in reach.dist and repo.nodes[t].inline_test:
                tests[t].append(Reason("changed", "inline tests in changed file", [t]))

        # references: fixtures / deleted modules mentioned by name in other files
        refs = self._references(ghosts)
        ref_seeds: dict[str, str] = {}
        for token, files in refs.items():
            for f in files:
                if f not in seeds and f != ghosts[token]:
                    ref_seeds.setdefault(f, ghosts[token])
        if ref_seeds:
            rr = self.graph.reach(list(ref_seeds))
            for t in repo.tests:
                if t in rr.dist:
                    ch = rr.chain(t)
                    tests[t].append(Reason("reference", f"{ref_seeds[ch[0]]} is mentioned in {ch[0]}", ch, 0.9))

        mapped: set[str] = set()
        for p in src_changed:
            if any(r.chain and r.chain[0] == p for rs in tests.values() for r in rs if r.kind == "static"):
                mapped.add(p)
        # naming + history
        for p in src_changed:
            for t in self._naming(p):
                tests[t].append(Reason("naming", f"{posixpath.basename(t)} matches {posixpath.basename(p)}", [p, t], 0.8))
                mapped.add(p)
            if self.cochange is not None:
                for t, sup, conf in self.cochange.query(p, cfg.cochange_min_support, cfg.cochange_min_confidence):
                    if repo.has(t):
                        tests[t].append(Reason("cochange", f"changed together {sup}x ({conf:.0%} of edits to {posixpath.basename(p)})", [p, t], conf))
                        mapped.add(p)
        for token, p in ghosts.items():
            if refs.get(token):
                mapped.add(p)

        # fallback for source files nothing else explains
        for p in src_changed:
            node = repo.nodes.get(p)
            if p in mapped or (node is not None and node.is_test):
                continue
            if node is not None and node.lang is None and p in ghosts.values():
                unmapped.append(p)
                continue
            lang = node.lang if node else None
            if safety == "paranoid":
                pool = [t for t in repo.tests if lang is None or repo.nodes[t].lang == lang]
                for t in pool:
                    tests[t].append(Reason("fallback", f"no mapping for {p}; paranoid runs all {lang or ''} tests".replace("  ", " "), [p, t], 0.1))
                if not pool:
                    unmapped.append(p)
            elif safety == "normal" and node is not None:
                d = posixpath.dirname(p)
                got: list[str] = []
                while d:
                    got = [t for t in repo.tests if t.startswith(d + "/") and repo.nodes[t].lang == lang]
                    if got:
                        break
                    d = posixpath.dirname(d)
                if not got:  # mirrored layout: src/<area>/x.py <-> tests/**/<area>/..
                    area = posixpath.basename(posixpath.dirname(p)).lower()
                    if len(area) >= 3 and area not in GENERIC_STEMS:
                        got = [t for t in repo.tests if repo.nodes[t].lang == lang and area in t.lower().split("/")[:-1]]
                for t in got:
                    tests[t].append(Reason("fallback", f"nearest tests to unmapped {p}", [p, t], 0.2))
                if not got:
                    unmapped.append(p)
            else:
                unmapped.append(p)
        if max_depth is not None:
            for t in list(tests):
                keep = [r for r in tests[t] if r.kind not in ("static", "reference") or len(r.chain) - 1 <= max_depth]
                if keep:
                    tests[t] = keep
                else:
                    del tests[t]
        return Selection(
            dict(tests), len(repo.tests), sorted(changed), sorted(set(ignored)),
            sorted(set(unmapped)), safety, triggers,
        )
