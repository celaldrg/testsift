import json

import pytest

from conftest import git
from testsift.cli import main

FILES = {
    "app/__init__.py": "", "app/a.py": "A = 1\n", "app/b.py": "B = 1\n",
    "tests/test_a.py": "from app import a\n", "tests/test_b.py": "from app import b\n",
}


@pytest.fixture
def repo(project):
    project.write(FILES).commit("init")
    git(project.root, "checkout", "-q", "-b", "feature")
    return project


def run(capsys, *args):
    code = main(list(args))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_select_against_base_uses_branch_and_worktree(repo, capsys):
    repo.write({"app/a.py": "A = 2\n"}).commit("edit a")
    repo.write({"app/b.py": "B = 2\n"})  # uncommitted edit
    code, out, _ = run(capsys, "-C", str(repo.root), "--base", "main", "-f", "paths")
    assert code == 0 and out.split() == ["tests/test_a.py", "tests/test_b.py"]


def test_select_untracked_files_count(repo, capsys):
    repo.write({"app/new.py": "import app.a\n", "tests/test_new.py": "import app.new\n"})
    _, out, _ = run(capsys, "-C", str(repo.root), "--base", "main", "-f", "paths")
    assert "tests/test_new.py" in out.split()


def test_default_command_is_select(repo, capsys):
    repo.write({"app/a.py": "A = 3\n"})
    code, out, _ = run(capsys, "-C", str(repo.root), "--base", "main", "--color", "never")
    assert code == 0 and "run 1 of 2 tests" in out and "tests/test_a.py" in out


def test_json_format(repo, capsys):
    repo.write({"app/a.py": "A = 3\n"})
    _, out, _ = run(capsys, "-C", str(repo.root), "--base", "main", "-f", "json")
    d = json.loads(out)
    assert d["selected_count"] == 1 and d["total_tests"] == 2
    assert d["selected"][0]["reasons"][0]["chain"] == ["app/a.py", "tests/test_a.py"]


def test_formats(repo, capsys):
    repo.write({"app/a.py": "A = 3\n"})
    base = ["-C", str(repo.root), "--base", "main", "-f"]
    assert run(capsys, *base, "pytest")[1].strip() == "tests/test_a.py"
    assert json.loads(run(capsys, *base, "matrix")[1]) == {"include": [{"test": "tests/test_a.py"}]}
    assert run(capsys, *base, "jest")[1].strip() == ""  # no JS tests selected


def test_staged_only(repo, capsys):
    repo.write({"app/a.py": "A = 4\n", "app/b.py": "B = 4\n"})
    git(repo.root, "add", "app/a.py")
    _, out, _ = run(capsys, "-C", str(repo.root), "--staged", "-f", "paths")
    assert out.split() == ["tests/test_a.py"]


def test_files_and_stdin(repo, capsys, monkeypatch):
    _, out, _ = run(capsys, "-C", str(repo.root), "--files", "app/b.py", "-f", "paths")
    assert out.split() == ["tests/test_b.py"]
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO("app/a.py\n"))
    _, out, _ = run(capsys, "-C", str(repo.root), "--stdin", "-f", "paths")
    assert out.split() == ["tests/test_a.py"]


def test_fail_if_empty(repo, capsys):
    code, _, _ = run(capsys, "-C", str(repo.root), "--files", "README.md", "--fail-if-empty", "-f", "paths")
    assert code == 1


def test_why(repo, capsys):
    code, out, _ = run(capsys, "-C", str(repo.root), "--files", "app/a.py", "why", "tests/test_a.py", "--color", "never") if False else \
        run(capsys, "why", "-C", str(repo.root), "--files", "app/a.py", "--color", "never", "tests/test_a.py")
    assert code == 0 and "app/a.py → tests/test_a.py" in out
    code, out, _ = run(capsys, "why", "-C", str(repo.root), "--files", "app/a.py", "--color", "never", "tests/test_b.py")
    assert code == 1 and "not selected" in out


def test_graph_json(repo, capsys):
    _, out, _ = run(capsys, "graph", "-C", str(repo.root), "--json")
    d = json.loads(out)
    assert d["tests"] == 2 and d["edges"] >= 2 and d["languages"]["python"] == 5


def test_unknown_base_is_a_clean_error(repo, capsys):
    code, _, err = run(capsys, "-C", str(repo.root), "--base", "nope")
    assert code == 2 and "unknown git ref" in err


def test_not_a_repo(tmp_path, capsys):
    code, _, err = run(capsys, "-C", str(tmp_path), "--files", "a.py")
    assert code == 2 and "not inside a git repository" in err


def test_run_appends_selected_paths(repo, capsys):
    repo.write({"app/b.py": "B = 9\n"})
    code, _, _ = run(capsys, "run", "-C", str(repo.root), "--base", "main", "--", "python3", "-c", "import sys; print(sys.argv[1:]); sys.exit(0)", "{}")
    assert code == 0


def test_run_nothing_to_do(repo, capsys):
    code, out, _ = run(capsys, "run", "-C", str(repo.root), "--files", "README.md", "--", "false")
    assert code == 0 and "nothing to run" in out


def test_run_propagates_exit_code(repo, capsys):
    code, _, _ = run(capsys, "run", "-C", str(repo.root), "--files", "app/a.py", "--", "python3", "-c", "import sys; sys.exit(7)", "{}")
    assert code == 7


def test_backtest_command(project, capsys):
    project.write({"m/xylo.py": "0", "tests/test_xylo.py": "0"}).commit()
    for i in range(1, 5):
        project.write({"m/xylo.py": str(i), "tests/test_xylo.py": str(i)}).commit(f"c{i}")
    code, out, _ = run(capsys, "backtest", "-C", str(project.root), "-n", "4", "--json")
    d = json.loads(out)
    assert code == 0 and d["commits_evaluated"] == 4
    assert d["variants"][-1]["recall"] == 1.0


def test_version(capsys):
    with pytest.raises(SystemExit):
        main(["--version"])
    assert "testsift 0.1.0" in capsys.readouterr().out
