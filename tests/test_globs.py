import pytest

from testsift.globs import match, match_any


@pytest.mark.parametrize("pat,path,ok", [
    ("*.md", "README.md", True),
    ("*.md", "docs/a/README.md", True),
    ("docs/", "docs/a.txt", True),
    ("docs/", "src/docs/a.txt", True),
    ("/docs", "src/docs/a.txt", False),
    ("src/**/*.py", "src/a/b/c.py", True),
    ("src/**/*.py", "src/c.py", True),
    ("src/**/*.py", "lib/c.py", False),
    ("requirements*.txt", "requirements-dev.txt", True),
    ("requirements*.txt", "sub/requirements.txt", True),
    (".github/workflows/", ".github/workflows/ci.yml", True),
    ("Makefile", "a/b/Makefile", True),
    ("Makefile", "a/Makefile.bak", False),
    ("tsconfig*.json", "pkg/tsconfig.build.json", True),
    ("a?c", "abc", True),
    ("a?c", "a/c", False),
    ("[ab].py", "a.py", True),
])
def test_match(pat, path, ok):
    assert match(pat, path) is ok


def test_match_any():
    assert match_any(["x/", "*.md"], "a.md")
    assert not match_any([], "a.md")
