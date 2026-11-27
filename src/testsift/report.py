"""Human-readable terminal output."""

from __future__ import annotations

import os
import posixpath
import sys

from .select import PRIORITY, Selection


class Style:
    def __init__(self, color: bool):
        self.on = color

    def _w(self, code: str, s: str) -> str:
        return f"\x1b[{code}m{s}\x1b[0m" if self.on else s

    def bold(self, s): return self._w("1", s)
    def dim(self, s): return self._w("2", s)
    def green(self, s): return self._w("32", s)
    def yellow(self, s): return self._w("33", s)
    def red(self, s): return self._w("31", s)
    def cyan(self, s): return self._w("36", s)
    def blue(self, s): return self._w("34", s)
    def magenta(self, s): return self._w("35", s)


def want_color(flag: str) -> bool:
    if flag == "always":
        return True
    if flag == "never" or os.environ.get("NO_COLOR"):
        return False
    return sys.stdout.isatty()


KIND_STYLE = {"changed": "yellow", "trigger": "red", "static": "cyan", "reference": "magenta",
              "naming": "green", "cochange": "blue", "fallback": "yellow"}


_AMBIGUOUS = {"__init__.py", "mod.rs", "tests.py", "lib.rs", "main.rs", "main.go"}


def _label(path: str) -> str:
    base = posixpath.basename(path)
    if base in _AMBIGUOUS or base.startswith("index."):
        parent = posixpath.basename(posixpath.dirname(path))
        return f"{parent}/{base}" if parent else base
    return base


def short_chain(chain: list[str]) -> str:
    names = [_label(c) for c in chain]
    if len(names) > 4:
        names = names[:2] + ["…"] + names[-1:]
    return " → ".join(names)


def pct(a: int, b: int) -> str:
    return f"{(100.0 * a / b):.1f}%" if b else "0%"


def render_text(sel: Selection, st: Style, base_label: str, limit: int = 40, explain: bool = True) -> str:
    n, total = len(sel.tests), sel.total_tests
    lines: list[str] = []
    lines.append(f"{st.bold('testsift')} {st.dim('·')} {len(sel.changed)} changed file{'s' if len(sel.changed) != 1 else ''} {st.dim(base_label)} {st.dim('· safety ' + sel.safety)}")
    lines.append("")
    saved = 100.0 - (100.0 * n / total if total else 100.0)
    head = f"run {st.bold(str(n))} of {total} tests ({pct(n, total)})"
    lines.append("  " + head + (f"  {st.green(f'skip {total - n} · {saved:.1f}% saved')}" if total else ""))
    lines.append("")
    if sel.triggers:
        lines.append("  " + st.red("trigger files changed: ") + ", ".join(sel.triggers[:6]) + (" …" if len(sel.triggers) > 6 else ""))
        lines.append("")
    kinds_w = 9
    items = sorted(sel.tests, key=lambda t: (PRIORITY.index(sel.primary(t).kind), len(sel.primary(t).chain), t))
    for t in items[:limit]:
        r = sel.primary(t)
        k = getattr(st, KIND_STYLE.get(r.kind, "dim"))(r.kind.ljust(kinds_w))
        if explain:
            why = short_chain(r.chain) if r.kind in ("static", "reference") and r.chain else r.detail
            lines.append(f"  {k} {t}  {st.dim(why)}")
        else:
            lines.append(f"  {k} {t}")
    if len(items) > limit:
        lines.append(st.dim(f"  … and {len(items) - limit} more (use --format paths or json for the full list)"))
    if sel.unmapped:
        lines.append("")
        lines.append("  " + st.yellow(f"{len(sel.unmapped)} changed file(s) mapped to no test") + st.dim(" (try --safety paranoid):"))
        for u in sel.unmapped[:8]:
            lines.append(f"    {u}")
    if sel.ignored:
        lines.append("")
        lines.append(st.dim(f"  ignored {len(sel.ignored)} non-code file(s): " + ", ".join(sel.ignored[:5]) + (" …" if len(sel.ignored) > 5 else "")))
    return "\n".join(lines)


def render_why(sel: Selection, test: str, st: Style) -> str:
    if test not in sel.tests:
        return f"{test} is not selected for this change."
    out = [f"{st.bold(test)} is selected because:"]
    for r in sorted(sel.tests[test], key=lambda r: (len(r.chain), r.kind)):
        k = getattr(st, KIND_STYLE.get(r.kind, "dim"))(r.kind)
        if r.chain:
            out.append(f"  {k}: " + " → ".join(r.chain))
            if r.detail:
                out.append(st.dim(f"    {r.detail}"))
        else:
            out.append(f"  {k}: {r.detail}")
    return "\n".join(out)
