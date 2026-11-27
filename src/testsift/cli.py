from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

from . import __version__
from .backtest import run as run_backtest
from .cochange import CoChange
from .config import SAFETY_LEVELS, Config, ConfigError
from .formats import FORMATS, render
from .graph import Graph
from .repo import GitError, Repo, changed_since, default_base, find_root, merge_base, run_git, staged_changes
from .report import Style, pct, render_text, render_why, want_color
from .select import Selector


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("-C", dest="path", default=".", metavar="DIR", help="repository directory (default: .)")
    p.add_argument("--base", metavar="REF", help="compare against merge-base(REF, HEAD) (default: origin/main, origin/master, main or master)")
    p.add_argument("--staged", action="store_true", help="use only staged changes")
    p.add_argument("--files", nargs="+", metavar="FILE", help="treat these paths as the changed files")
    p.add_argument("--stdin", action="store_true", help="read changed paths from stdin, one per line")
    p.add_argument("--safety", choices=SAFETY_LEVELS, help="what to do with changed files nothing maps to: low=skip, normal=nearest tests, paranoid=whole language")
    p.add_argument("--max-depth", type=int, metavar="N", help="drop import chains longer than N hops (a fast first tier)")
    p.add_argument("--no-history", action="store_true", help="do not mine git history for co-changing tests")
    p.add_argument("--color", choices=("auto", "always", "never"), default="auto")


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="testsift", description="Run only the tests a change can affect, and see why.")
    ap.add_argument("--version", action="version", version=f"testsift {__version__}")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("select", allow_abbrev=False, help="list the tests affected by the current change (default)")
    _common(s)
    s.add_argument("-f", "--format", choices=FORMATS, default="text")
    s.add_argument("--limit", type=int, default=40, help="rows to show in text format")
    s.add_argument("--fail-if-empty", action="store_true", help="exit 1 when no test is selected")
    w = sub.add_parser("why", allow_abbrev=False, help="explain why a test is (or is not) selected")
    _common(w)
    w.add_argument("test")
    g = sub.add_parser("graph", allow_abbrev=False, help="print dependency-graph statistics")
    _common(g)
    g.add_argument("--json", action="store_true")
    b = sub.add_parser("backtest", allow_abbrev=False, help="measure recall and savings against your recent commits")
    _common(b)
    b.add_argument("-n", "--commits", type=int, default=200, help="number of recent commits to evaluate")
    b.add_argument("--json", action="store_true")
    r = sub.add_parser("run", allow_abbrev=False, help="run a test command on the selected tests: testsift run -- pytest")
    _common(r)
    r.add_argument("command", nargs=argparse.REMAINDER, help="command; selected files are appended (or substituted for {})")
    return ap


def _changed(args, root: Path) -> tuple[dict[str, str], str]:
    if args.files:
        return {f.replace("\\", "/").removeprefix("./"): "M" for f in args.files}, "given files"
    if args.stdin:
        return {ln.strip(): "M" for ln in sys.stdin if ln.strip()}, "paths from stdin"
    if args.staged:
        return staged_changes(root), "staged changes"
    base_ref = args.base or default_base(root)
    mb = merge_base(root, base_ref)
    label = f"since {base_ref} ({mb[:7]})"
    return changed_since(root, mb), label


def _prepare(args):
    root = find_root(Path(args.path).resolve())
    cfg = Config.load(root)
    repo = Repo(root, cfg)
    graph = Graph.build(repo)
    cc = None
    if not getattr(args, "no_history", False) and getattr(args, "cmd", None) != "graph":
        cc = CoChange.build(repo, cfg.cochange_commits, cfg.cochange_max_files)
    return root, cfg, repo, graph, cc


def main(argv: list[str] | None = None) -> int:
    ap = _build_parser()
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or (argv[0].startswith("-") and argv[0] not in ("-h", "--help", "--version")):
        argv = ["select", *argv]
    args = ap.parse_args(argv)
    try:
        return _dispatch(args)
    except (GitError, ConfigError) as e:
        print(f"testsift: {e}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0


def _dispatch(args) -> int:
    root, cfg, repo, graph, cc = _prepare(args)
    st = Style(want_color(args.color))
    if args.cmd == "graph":
        langs: dict[str, int] = {}
        for n in repo.nodes.values():
            if n.lang:
                langs[n.lang] = langs.get(n.lang, 0) + 1
        info = {"files": len(repo.nodes), "tests": len(repo.tests), "edges": graph.edge_count, "languages": langs}
        if args.json:
            print(json.dumps(info, indent=2))
        else:
            print(f"{st.bold('testsift graph')}\n  files     {info['files']}\n  tests     {info['tests']}\n  edges     {info['edges']}")
            print("  languages " + ", ".join(f"{k} {v}" for k, v in sorted(langs.items(), key=lambda x: -x[1])))
        return 0
    if args.cmd == "backtest":
        res = run_backtest(repo, graph, cfg, args.commits, args.safety or cfg.safety)
        if args.json:
            print(json.dumps({"commits_evaluated": res.commits_evaluated, "commits_skipped": res.commits_skipped,
                              "total_tests": res.total_tests, "variants": [v.__dict__ for v in res.variants]}, indent=2))
            return 0
        print(f"{st.bold('testsift backtest')} {st.dim('·')} last {args.commits} commits, {res.total_tests} tests")
        print(st.dim(f"  evaluated {res.commits_evaluated} commits that changed code and tests together; skipped {res.commits_skipped}"))
        print()
        print(f"  {'signals':<26} {'recall':>8} {'full recall':>12} {'tests run (mean)':>17} {'median':>8}")
        for v in res.variants:
            print(f"  {v.name:<26} {v.recall * 100:7.1f}% {v.full_recall * 100:11.1f}% {v.selected_frac * 100:16.1f}% {v.median_selected_frac * 100:7.1f}%")
        print(st.dim("  recall = share of the test files a commit edited that testsift picked from the code edits alone"))
        return 0

    changed, label = _changed(args, root)
    sel = Selector(repo, graph, cc, cfg).select(changed, args.safety, args.max_depth)
    meta = {"base": label}
    if args.cmd == "why":
        t = args.test.replace("\\", "/")
        print(render_why(sel, t, st))
        return 0 if t in sel.tests else 1
    if args.cmd == "run":
        cmd = [c for c in args.command if c != "--"] if args.command and args.command[0] == "--" else list(args.command)
        if not cmd:
            print("testsift: run needs a command, e.g. testsift run -- pytest", file=sys.stderr)
            return 2
        if not sel.tests:
            print(f"testsift: no tests affected by {len(sel.changed)} changed file(s); nothing to run")
            return 0
        runner = Path(cmd[0]).name
        if "{}" in cmd:
            i = cmd.index("{}")
            cmd = cmd[:i] + sel.selected + cmd[i + 1:]
        elif Path(cmd[0]).name == "go":
            cmd += shlex.split(render("go", sel, repo, meta))
        elif any(Path(c).name in ("jest", "vitest") for c in cmd):
            cmd += (["--runTestsByPath"] if "jest" in cmd else []) + sel.selected
        else:
            cmd += sel.selected
        print(st.dim(f"testsift: running {len(sel.tests)}/{sel.total_tests} tests: {runner} …"), file=sys.stderr)
        return subprocess.call(cmd, cwd=root)
    # select
    if args.format == "text":
        print(render_text(sel, st, label, args.limit))
    else:
        out = render(args.format, sel, repo, meta)
        if out:
            print(out)
    return 1 if (args.fail_if_empty and not sel.tests) else 0
