import json

from testsift.formats import render
from testsift.report import Style, render_text, render_why


def _sel(project, files, changed, **kw):
    project.write(files).commit()
    repo = project.repo()
    return repo, project.select(changed, **kw)


def test_go_packages_deduplicated(project):
    repo, s = _sel(project, {
        "go.mod": "module m\n", "p/p.go": "package p\n", "p/a_test.go": "package p\n", "p/b_test.go": "package p\n",
        "q/q.go": "package q\n", "q/q_test.go": "package q\n",
    }, ["p/p.go", "q/q.go"])
    assert render("go", s, repo, {}) == "./p ./q"


def test_cargo_targets(project):
    repo, s = _sel(project, {
        "Cargo.toml": '[package]\nname="c"\n', "src/lib.rs": "pub mod a;\n", "src/a.rs": "#[cfg(test)]\nmod t {}\n",
        "tests/api.rs": "use c::a::x;\n",
    }, ["src/a.rs"])
    out = render("cargo", s, repo, {}).split(" --")
    assert "test api" in render("cargo", s, repo, {}) and "--lib" in render("cargo", s, repo, {})


def test_maven_and_gradle(project):
    repo, s = _sel(project, {
        "src/main/java/a/S.java": "package a;\nclass S {}\n",
        "src/test/java/a/STest.java": "package a;\nclass STest { S s; }\n",
    }, ["src/main/java/a/S.java"])
    assert render("maven", s, repo, {}) == "-Dtest=a.STest"
    assert render("gradle", s, repo, {}) == "--tests a.STest"


def test_pytest_quotes_paths(project):
    repo, s = _sel(project, {"tests/test_my file.py": "", "m.py": ""}, ["tests/test_my file.py"])
    assert render("pytest", s, repo, {}) == "'tests/test_my file.py'"


def test_json_has_reason_chain(project):
    repo, s = _sel(project, {"a.py": "", "test_a.py": "import a\n"}, ["a.py"])
    d = json.loads(render("json", s, repo, {"base": "x"}))
    assert d["base"] == "x" and d["selected"][0]["reasons"][0]["kind"] == "static"


def test_text_report_and_why(project):
    repo, s = _sel(project, {"a.py": "", "test_a.py": "import a\n", "test_b.py": "", "NOTES.md": ""}, ["a.py", "NOTES.md"])
    text = render_text(s, Style(False), "since main")
    assert "run 1 of 2 tests (50.0%)" in text and "skip 1" in text and "ignored 1 non-code" in text
    assert "a.py → test_a.py" in text
    assert "\x1b[" in render_text(s, Style(True), "since main")
    assert "is selected because" in render_why(s, "test_a.py", Style(False))
    assert "not selected" in render_why(s, "test_b.py", Style(False))


def test_text_report_truncates(project):
    files = {f"t/test_{i}.py": "import core\n" for i in range(12)} | {"core.py": ""}
    repo, s = _sel(project, files, ["core.py"])
    assert "and 7 more" in render_text(s, Style(False), "x", limit=5)
