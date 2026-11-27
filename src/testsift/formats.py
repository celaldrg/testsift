"""Output formats for the selected tests."""

from __future__ import annotations

import json
import posixpath
import re
import shlex

from .repo import Repo
from .select import Selection

FORMATS = ("text", "paths", "json", "pytest", "jest", "vitest", "go", "cargo", "maven", "gradle", "matrix")


def _go_pkgs(sel: list[str]) -> list[str]:
    seen: list[str] = []
    for t in sel:
        if t.endswith(".go"):
            d = "./" + posixpath.dirname(t) if posixpath.dirname(t) else "."
            if d not in seen:
                seen.append(d)
    return seen


def _jvm_class(repo: Repo, t: str) -> str:
    text = repo.read(t) or ""
    m = re.search(r"(?m)^\s*package\s+([\w.]+)", text)
    stem = posixpath.splitext(posixpath.basename(t))[0]
    return f"{m.group(1)}.{stem}" if m else stem


def _cargo(sel: list[str]) -> list[str]:
    args: list[str] = []
    for t in sel:
        if not t.endswith(".rs"):
            continue
        parts = t.split("/")
        if "tests" in parts:
            i = len(parts) - 1 - parts[::-1].index("tests")
            rest = parts[i + 1:]
            name = rest[0][:-3] if rest[0].endswith(".rs") else rest[0]
            tok = f"--test {name}"
        else:
            tok = "--lib"
        if tok not in args:
            args.append(tok)
    return args


def render(fmt: str, selection: Selection, repo: Repo, meta: dict) -> str:
    sel = selection.selected
    if fmt == "paths":
        return "\n".join(sel)
    if fmt == "pytest":
        return " ".join(shlex.quote(t) for t in sel if t.endswith(".py"))
    if fmt in ("jest", "vitest"):
        js = [shlex.quote(t) for t in sel if re.search(r"\.[cm]?[jt]sx?$", t)]
        if not js:
            return ""
        return ("--runTestsByPath " if fmt == "jest" else "run ") + " ".join(js)
    if fmt == "go":
        return " ".join(shlex.quote(p) for p in _go_pkgs(sel))
    if fmt == "cargo":
        return " ".join(_cargo(sel))
    if fmt in ("maven", "gradle"):
        classes = [_jvm_class(repo, t) for t in sel if t.endswith((".java", ".kt"))]
        if fmt == "maven":
            return "-Dtest=" + ",".join(classes) if classes else ""
        return " ".join(f"--tests {c}" for c in classes)
    if fmt == "matrix":
        return json.dumps({"include": [{"test": t} for t in sel]}, separators=(",", ":"))
    if fmt == "json":
        doc = {
            **meta,
            "safety": selection.safety,
            "total_tests": selection.total_tests,
            "selected_count": len(sel),
            "changed": selection.changed,
            "ignored": selection.ignored,
            "unmapped": selection.unmapped,
            "triggers": selection.triggers,
            "selected": [
                {"path": t, "reasons": [r.to_dict() for r in sorted(selection.tests[t], key=lambda r: len(r.chain))]}
                for t in sel
            ],
        }
        return json.dumps(doc, indent=2, ensure_ascii=False)
    raise ValueError(f"unknown format: {fmt}")
