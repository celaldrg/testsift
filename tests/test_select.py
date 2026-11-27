import pytest

BASE = {
    "app/__init__.py": "", "app/billing.py": "x = 1\n", "app/users.py": "y = 1\n", "app/misc.py": "z = 1\n",
    "tests/test_billing.py": "from app import billing\n", "tests/test_users.py": "from app import users\n",
    "docs/guide.md": "hi\n", "README.md": "hi\n",
}


def test_changed_test_selects_itself(project):
    project.write(BASE).commit()
    s = project.select(["tests/test_users.py"])
    assert s.primary("tests/test_users.py").kind == "changed"
    assert "tests/test_billing.py" not in s.tests


def test_docs_are_ignored(project):
    project.write(BASE).commit()
    s = project.select(["README.md", "docs/guide.md"])
    assert not s.tests and set(s.ignored) == {"README.md", "docs/guide.md"}


def test_trigger_selects_all_tests(project):
    project.write({**BASE, "pyproject.toml": "[project]\n"}).commit()
    s = project.select(["pyproject.toml"])
    assert set(s.tests) == {"tests/test_billing.py", "tests/test_users.py"}
    assert s.triggers == ["pyproject.toml"]


def test_trigger_scoped_to_its_directory(project):
    project.write({
        "svc1/package.json": "{}", "svc1/a.test.js": "", "svc2/b.test.js": "", "svc2/b.js": "",
    }).commit()
    s = project.select(["svc1/package.json"])
    assert set(s.tests) == {"svc1/a.test.js"}


def test_workflow_change_triggers_everything(project):
    project.write({**BASE, ".github/workflows/ci.yml": "on: push\n"}).commit()
    assert len(project.select([".github/workflows/ci.yml"]).tests) == 2


def test_custom_triggers_and_exclude(project):
    project.write({**BASE, "ops/deploy.sh": "#!/bin/sh\n"}).commit()
    s = project.select(["ops/deploy.sh"], triggers=["ops/deploy.sh"])
    assert len(s.tests) == 2
    s2 = project.select(["app/billing.py"], exclude=["app/"])
    assert not s2.tests


def test_naming_convention_without_imports(project):
    project.write({"lib/parser.py": "", "tests/test_parser.py": "# nothing imported\n"}).commit()
    s = project.select(["lib/parser.py"])
    assert s.primary("tests/test_parser.py").kind == "naming"


def test_generic_stems_only_match_nearby(project):
    project.write({
        "a/index.ts": "", "a/index.test.ts": "", "b/index.test.ts": "", "a/a.test.ts": "",
    }).commit()
    s = project.select(["a/index.ts"], safety="low")
    assert "a/index.test.ts" in s.tests and "b/index.test.ts" not in s.tests


def test_fixture_reference(project):
    project.write({
        "tests/test_load.py": "open('data/prices.json')\n", "tests/test_other.py": "",
        "data/prices.json": "{}",
    }).commit()
    s = project.select(["data/prices.json"])
    assert s.primary("tests/test_load.py").kind == "reference"
    assert "tests/test_other.py" not in s.tests


def test_fixture_reference_through_source_module(project):
    project.write({
        "app/loader.py": "PATH = 'schema.sql'\n", "tests/test_loader.py": "import app.loader\n",
        "db/schema.sql": "create table t();\n", "tests/test_x.py": "",
    }).commit()
    s = project.select(["db/schema.sql"])
    assert s.primary("tests/test_loader.py").chain == ["app/loader.py", "tests/test_loader.py"]


def test_unreferenced_data_file_is_unmapped(project):
    project.write({"tests/test_a.py": "", "assets/blob.bin2": "x"}).commit()
    s = project.select(["assets/blob.bin2"])
    assert s.unmapped == ["assets/blob.bin2"] and not s.tests


def test_deleted_module_finds_remaining_importers(project):
    project.write({"app/old_thing.py": "", "tests/test_x.py": "import app.old_thing\n", "tests/test_y.py": ""}).commit()
    (project.root / "app/old_thing.py").unlink()
    s = project.select({"app/old_thing.py": "D"})
    assert "tests/test_x.py" in s.tests and "tests/test_y.py" not in s.tests


@pytest.mark.parametrize("safety,expected", [("low", set()), ("normal", set()), ("paranoid", {"tests/test_billing.py", "tests/test_users.py", "web/t.test.js"})])
def test_safety_levels_for_unmapped_python(project, safety, expected):
    project.write({**BASE, "web/t.test.js": ""}).commit()
    s = project.select(["app/misc.py"], safety=safety)
    got = set(s.tests)
    if safety == "paranoid":
        expected = {"tests/test_billing.py", "tests/test_users.py"}  # same language only
    assert got == expected
    assert (not got) == (safety != "paranoid")
    if safety != "paranoid":
        assert s.unmapped == ["app/misc.py"]


def test_normal_fallback_stays_inside_nearest_test_directory(project):
    project.write({
        "pkg_a/core.py": "", "pkg_a/tests/test_a.py": "", "pkg_b/tests/test_b.py": "",
        "pkg_a/helper.py": "",
    }).commit()
    s = project.select(["pkg_a/helper.py"], safety="normal")
    assert set(s.tests) == {"pkg_a/tests/test_a.py"}


def test_max_depth_limits_chains(project):
    project.write({
        "m/a.py": "", "m/b.py": "import m.a\n", "m/c.py": "import m.b\n", "tests/test_c.py": "import m.c\n",
        "tests/test_b.py": "import m.b\n",
    }).commit()
    s = project.select(["m/a.py"], max_depth=2, safety="low")
    assert set(s.tests) == {"tests/test_b.py"}
    assert set(project.select(["m/a.py"], safety="low").tests) == {"tests/test_b.py", "tests/test_c.py"}


def test_conftest_scopes_to_directory(project):
    project.write({
        "tests/unit/conftest.py": "", "tests/unit/test_a.py": "", "tests/integ/test_b.py": "",
    }).commit()
    s = project.select(["tests/unit/conftest.py"])
    assert set(s.tests) == {"tests/unit/test_a.py"}


def test_cochange_history_signal(project):
    files = {"svc/payments.py": "a=0\n", "tests/test_zz.py": "x=0\n", "tests/test_other.py": "y=0\n"}
    project.write(files).commit()
    for i in range(1, 4):
        project.write({"svc/payments.py": f"a={i}\n", "tests/test_zz.py": f"x={i}\n"}).commit(f"c{i}")
    s = project.select(["svc/payments.py"], history=True, safety="low")
    r = s.primary("tests/test_zz.py")
    assert r.kind == "cochange" and "4x" in r.detail
    assert "tests/test_other.py" not in s.tests
    assert "tests/test_zz.py" not in project.select(["svc/payments.py"], history=False, safety="low").tests


def test_cochange_ignores_bulk_commits_and_low_support(project):
    project.write({"s.py": "0", "tests/test_t.py": "0", **{f"f{i}.py": "0" for i in range(70)}}).commit()
    project.write({f.name: "1" for f in project.root.glob("*.py")} | {"tests/test_t.py": "1"}).commit("bulk")
    project.write({"s.py": "2", "tests/test_t.py": "2"}).commit("once")
    s = project.select(["s.py"], history=True, safety="low")
    assert "tests/test_t.py" not in s.tests  # one real co-change < min_support 2


def test_every_selected_test_has_reason(project):
    project.write(BASE).commit()
    s = project.select(["app/billing.py", "README.md"])
    assert all(rs for rs in s.tests.values())


def test_normal_fallback_mirrors_area_names(project):
    project.write({"src/billing/util2.py": "", "tests/billing/test_x.py": "", "tests/other/test_y.py": ""}).commit()
    s = project.select(["src/billing/util2.py"], safety="normal")
    assert set(s.tests) == {"tests/billing/test_x.py"}
