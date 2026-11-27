"""Backtest: how well would testsift have picked the tests that real commits touched?

For each recent commit, the non-test files it changed are fed to the selector and the
result is compared with the test files the same commit modified. History used for the
co-change signal only ever comes from *older* commits, so the numbers are not leaked.
The dependency graph is the one at the current checkout.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass

from . import globs
from .cochange import CoChange, load_history
from .config import Config
from .graph import Graph
from .repo import Repo
from .select import Selector

# name -> (reason kinds that count, max import depth for static/reference reasons)
VARIANTS: dict[str, tuple[set[str], int | None]] = {
    "static imports": ({"static", "reference"}, None),
    "+ naming": ({"static", "reference", "naming"}, None),
    "+ history (all)": ({"static", "reference", "naming", "cochange", "fallback"}, None),
    "fast tier (--max-depth 2)": ({"static", "reference", "naming", "cochange", "fallback"}, 2),
}


def _counts(r, kinds, max_depth) -> bool:
    if r.kind not in kinds:
        return False
    if max_depth is not None and r.kind in ("static", "reference") and len(r.chain) - 1 > max_depth:
        return False
    return True


@dataclass
class VariantResult:
    name: str
    recall: float
    full_recall: float
    selected_frac: float
    median_selected_frac: float


@dataclass
class BacktestResult:
    commits_evaluated: int
    commits_skipped: int
    total_tests: int
    variants: list[VariantResult]


def run(repo: Repo, graph: Graph, cfg: Config, n: int, safety: str = "normal") -> BacktestResult:
    history = load_history(repo.root, cfg.cochange_commits + n)  # newest first
    recent, older = history[:n], history[n:]
    cc = CoChange(repo, cfg.cochange_max_files)
    for files in reversed(older):
        cc.add_commit(files)
    sel = Selector(repo, graph, cc, cfg)
    total = len(repo.tests)
    stats: dict[str, list[tuple[float, float]]] = {v: [] for v in VARIANTS}
    skipped = 0
    for files in reversed(recent):  # oldest -> newest
        usable = [f for f in files if f in repo.nodes]
        tests = {f for f in usable if repo.nodes[f].is_test and not repo.nodes[f].inline_test}
        srcs = [f for f in usable if repo.nodes[f].is_source and not globs.match_any(cfg.ignore, f)]
        trig = any(globs.match_any(cfg.triggers, f) for f in usable)
        if not tests or not srcs or trig or len(files) > cfg.cochange_max_files:
            skipped += 1
            cc.add_commit(files)
            continue
        s = sel.select({f: "M" for f in srcs}, safety)
        for name, (kinds, md) in VARIANTS.items():
            picked = {t for t, rs in s.tests.items() if any(_counts(r, kinds, md) for r in rs)}
            recall = len(picked & tests) / len(tests)
            stats[name].append((recall, len(picked) / total if total else 0.0))
        cc.add_commit(files)
    out: list[VariantResult] = []
    for name, rows in stats.items():
        if rows:
            out.append(VariantResult(
                name, statistics.fmean(r for r, _ in rows),
                sum(1 for r, _ in rows if r >= 0.999) / len(rows),
                statistics.fmean(f for _, f in rows),
                statistics.median(f for _, f in rows),
            ))
    evaluated = len(next(iter(stats.values())))
    return BacktestResult(evaluated, skipped, total, out)
