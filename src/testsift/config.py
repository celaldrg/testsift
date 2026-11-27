"""Configuration: ``.testsift.toml`` plus built-in defaults."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

SAFETY_LEVELS = ("low", "normal", "paranoid")

DEFAULT_IGNORE = [
    "*.md", "*.mdx", "*.rst", "*.txt", "docs/", "doc/", "LICENSE*", "COPYING*", "CHANGELOG*",
    "AUTHORS*", "*.png", "*.jpg", "*.jpeg", "*.gif", "*.svg", "*.webp", "*.ico", ".gitignore",
    ".gitattributes", ".editorconfig", "CODEOWNERS", ".github/ISSUE_TEMPLATE/", ".github/*.md",
]

# Files that can change the behaviour of *every* test below their directory.
DEFAULT_TRIGGERS = [
    "package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lockb", "bun.lock",
    "requirements*.txt", "pyproject.toml", "setup.py", "setup.cfg", "poetry.lock", "uv.lock",
    "Pipfile", "Pipfile.lock", "tox.ini", "pytest.ini", "conftest.py", "noxfile.py",
    "go.mod", "go.sum", "go.work", "Cargo.toml", "Cargo.lock", "build.rs", "pom.xml",
    "build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts", "gradle.properties",
    "tsconfig*.json", "jest.config.*", "vitest.config.*", "vite.config.*", "babel.config.*",
    ".babelrc", "karma.conf.*", "Makefile", "justfile", "Dockerfile", ".github/workflows/",
    ".gitlab-ci.yml", ".circleci/", "Jenkinsfile", ".testsift.toml",
]


@dataclass
class Config:
    safety: str = "normal"
    ignore: list[str] = field(default_factory=lambda: list(DEFAULT_IGNORE))
    triggers: list[str] = field(default_factory=lambda: list(DEFAULT_TRIGGERS))
    test_globs: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    cochange_commits: int = 2000
    cochange_min_support: int = 2
    cochange_min_confidence: float = 0.30
    cochange_max_files: int = 60

    @staticmethod
    def load(root: Path) -> "Config":
        cfg = Config()
        p = root / ".testsift.toml"
        if not p.is_file():
            return cfg
        try:
            data = tomllib.loads(p.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, OSError) as e:
            raise ConfigError(f"{p.name}: {e}") from e
        sec = data.get("testsift", data)
        known = {
            "safety", "ignore", "extra_ignore", "triggers", "extra_triggers", "test_globs",
            "exclude", "cochange_commits", "cochange_min_support", "cochange_min_confidence",
            "cochange_max_files",
        }
        unknown = sorted(set(sec) - known)
        if unknown:
            raise ConfigError(f"{p.name}: unknown key(s): {', '.join(unknown)}")
        for key in ("ignore", "triggers", "test_globs", "exclude"):
            if key in sec:
                _need_list(sec[key], key)
                setattr(cfg, key, list(sec[key]))
        for key, attr in (("extra_ignore", "ignore"), ("extra_triggers", "triggers")):
            if key in sec:
                _need_list(sec[key], key)
                setattr(cfg, attr, getattr(cfg, attr) + list(sec[key]))
        if "safety" in sec:
            cfg.safety = str(sec["safety"])
            if cfg.safety not in SAFETY_LEVELS:
                raise ConfigError(f"safety must be one of {', '.join(SAFETY_LEVELS)}")
        for key, typ in (
            ("cochange_commits", int), ("cochange_min_support", int),
            ("cochange_min_confidence", float), ("cochange_max_files", int),
        ):
            if key in sec:
                try:
                    setattr(cfg, key, typ(sec[key]))
                except (TypeError, ValueError) as e:
                    raise ConfigError(f"{key}: expected {typ.__name__}") from e
        if not 0.0 <= cfg.cochange_min_confidence <= 1.0:
            raise ConfigError("cochange_min_confidence must be between 0 and 1")
        return cfg


class ConfigError(Exception):
    pass


def _need_list(v: object, key: str) -> None:
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise ConfigError(f"{key}: expected a list of strings")
