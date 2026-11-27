from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from testsift.cochange import CoChange
from testsift.config import Config
from testsift.graph import Graph
from testsift.repo import Repo
from testsift.select import Selector


def git(root: Path, *args: str) -> str:
    env = {
        "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "",
        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "",
        "PATH": __import__("os").environ["PATH"], "HOME": str(root), "GIT_CONFIG_NOSYSTEM": "1",
    }
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True, env=env).stdout


class Project:
    def __init__(self, root: Path):
        self.root = root
        git(root, "init", "-q", "-b", "main")

    def write(self, files: dict[str, str]) -> "Project":
        for rel, text in files.items():
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        return self

    def commit(self, msg: str = "c") -> "Project":
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", msg, "--allow-empty")
        return self

    def repo(self, **cfg) -> Repo:
        c = Config()
        for k, v in cfg.items():
            setattr(c, k, v)
        return Repo(self.root, c)

    def select(self, changed: list[str] | dict[str, str], history: bool = False, safety=None, max_depth=None, **cfg):
        repo = self.repo(**cfg)
        g = Graph.build(repo)
        cc = CoChange.build(repo, 500, 60) if history else None
        ch = changed if isinstance(changed, dict) else {c: "M" for c in changed}
        return Selector(repo, g, cc, repo.config).select(ch, safety, max_depth)


@pytest.fixture
def project(tmp_path: Path) -> Project:
    return Project(tmp_path)
