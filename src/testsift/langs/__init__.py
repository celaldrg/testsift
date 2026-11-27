"""Per-language import resolvers. Each returns edges ``(importer, imported, kind)``."""

from __future__ import annotations

from typing import Callable, Iterable

from ..repo import Repo

Edge = tuple[str, str, str]  # importer, imported, kind: "import" | "pkg" | "decl"


def all_resolvers() -> dict[str, Callable[[Repo], Iterable[Edge]]]:
    from . import golang, javascript, jvm, python, rust

    return {
        "python": python.resolve,
        "js": javascript.resolve,
        "go": golang.resolve,
        "rust": rust.resolve,
        "jvm": jvm.resolve,
    }
