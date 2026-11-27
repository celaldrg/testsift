"""Dependency graph over repo files, built from the per-language resolvers."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field

from .langs import all_resolvers
from .repo import Repo


@dataclass
class Reach:
    dist: dict[str, int]
    parent: dict[str, tuple[str, str] | None]

    def chain(self, node: str) -> list[str]:
        """Path from the changed seed down to ``node`` (inclusive)."""
        out = [node]
        cur = self.parent.get(node)
        while cur is not None:
            out.append(cur[0])
            cur = self.parent.get(cur[0])
        return out[::-1]


@dataclass
class Graph:
    dependents: dict[str, list[tuple[str, str]]] = field(default_factory=lambda: defaultdict(list))
    edge_count: int = 0

    @staticmethod
    def build(repo: Repo) -> "Graph":
        g = Graph()
        seen: set[tuple[str, str]] = set()
        for lang, fn in all_resolvers().items():
            if not repo.files_with_lang(lang):
                continue
            for src, dst, kind in fn(repo):
                if (src, dst) in seen or src not in repo.nodes or dst not in repo.nodes:
                    continue
                seen.add((src, dst))
                g.dependents[dst].append((src, kind))
                g.edge_count += 1
        return g

    def reach(self, seeds: list[str]) -> Reach:
        dist = {s: 0 for s in seeds}
        parent: dict[str, tuple[str, str] | None] = {s: None for s in seeds}
        q = deque(seeds)
        while q:
            x = q.popleft()
            for y, kind in self.dependents.get(x, ()):
                if y in dist:
                    continue
                dist[y] = dist[x] + 1
                parent[y] = (x, kind)
                if kind != "decl":  # a `mod x;` line only makes the parent a dependent, not its importers
                    q.append(y)
        return Reach(dist, parent)
