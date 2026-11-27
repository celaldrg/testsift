"""Co-change mining: which tests historically changed together with a source file."""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from .repo import Repo, run_git


def load_history(root: Path, limit: int) -> list[list[str]]:
    """Files touched by each of the last ``limit`` non-merge commits, newest first."""
    out = run_git(
        root, "-c", "core.quotepath=off", "log", "--no-merges", "--no-renames",
        f"-n{limit}", "--name-only", "--pretty=format:@@@", check=False,
    )
    commits: list[list[str]] = []
    for block in out.split("@@@"):
        files = [ln for ln in block.splitlines() if ln.strip()]
        if files:
            commits.append(files)
    return commits


class CoChange:
    def __init__(self, repo: Repo, max_files: int = 60):
        self.repo = repo
        self.max_files = max_files
        self.n_src: Counter[str] = Counter()
        self.co: dict[str, Counter[str]] = defaultdict(Counter)

    def add_commit(self, files: list[str]) -> None:
        if len(files) > self.max_files:
            return
        nodes = self.repo.nodes
        tests = [f for f in files if f in nodes and nodes[f].is_test]
        srcs = [f for f in files if f in nodes and not nodes[f].is_test]
        for s in srcs:
            self.n_src[s] += 1
            for t in tests:
                self.co[s][t] += 1

    @staticmethod
    def build(repo: Repo, limit: int, max_files: int) -> "CoChange":
        cc = CoChange(repo, max_files)
        for files in reversed(load_history(repo.root, limit)):
            cc.add_commit(files)
        return cc

    def query(self, src: str, min_support: int, min_conf: float) -> list[tuple[str, int, float]]:
        n = self.n_src.get(src, 0)
        if not n:
            return []
        res = []
        for t, c in self.co.get(src, {}).items():
            conf = c / n
            if c >= min_support and conf >= min_conf:
                res.append((t, c, conf))
        res.sort(key=lambda x: (-x[2], -x[1], x[0]))
        return res
