def test_direct_import_selected(project):
    project.write({
        "app/__init__.py": "",
        "app/core.py": "def f(): pass\n",
        "app/other.py": "def g(): pass\n",
        "tests/test_core.py": "from app.core import f\n",
        "tests/test_other.py": "import app.other\n",
    }).commit()
    s = project.select(["app/core.py"])
    assert "tests/test_core.py" in s.tests
    assert "tests/test_other.py" not in s.tests


def test_transitive_chain_explained(project):
    project.write({
        "pkg/__init__.py": "",
        "pkg/a.py": "from pkg import b\n",
        "pkg/b.py": "from . import c\n",
        "pkg/c.py": "X = 1\n",
        "tests/test_a.py": "import pkg.a\n",
    }).commit()
    s = project.select(["pkg/c.py"])
    r = s.primary("tests/test_a.py")
    assert r.kind == "static"
    assert r.chain == ["pkg/c.py", "pkg/b.py", "pkg/a.py", "tests/test_a.py"]


def test_relative_imports(project):
    project.write({
        "p/__init__.py": "", "p/sub/__init__.py": "",
        "p/sub/x.py": "from ..y import Y\n", "p/y.py": "Y = 1\n",
        "tests/test_x.py": "from p.sub import x\n",
    }).commit()
    assert "tests/test_x.py" in project.select(["p/y.py"]).tests


def test_from_import_of_submodule(project):
    project.write({
        "lib/__init__.py": "", "lib/util.py": "A = 1\n",
        "tests/test_u.py": "from lib import util\n",
    }).commit()
    assert "tests/test_u.py" in project.select(["lib/util.py"]).tests


def test_src_layout(project):
    project.write({
        "src/thing/__init__.py": "", "src/thing/m.py": "",
        "tests/test_m.py": "from thing.m import *\n",
    }).commit()
    assert "tests/test_m.py" in project.select(["src/thing/m.py"]).tests


def test_package_init_change_hits_importers_of_submodules(project):
    project.write({
        "pk/__init__.py": "", "pk/m.py": "", "tests/test_m.py": "import pk.m\n",
        "tests/test_z.py": "x = 1\n",
    }).commit()
    s = project.select(["pk/__init__.py"])
    assert "tests/test_m.py" in s.tests and "tests/test_z.py" not in s.tests


def test_syntax_error_file_falls_back_to_regex(project):
    project.write({
        "a.py": "x=1\n", "tests/test_a.py": "import a\ndef broken(:\n",
    }).commit()
    assert "tests/test_a.py" in project.select(["a.py"]).tests


def test_import_module_literal(project):
    project.write({
        "plugins/__init__.py": "", "plugins/p1.py": "",
        "tests/test_dyn.py": "import importlib\nimportlib.import_module('plugins.p1')\n",
    }).commit()
    assert "tests/test_dyn.py" in project.select(["plugins/p1.py"]).tests


def test_stdlib_names_do_not_resolve_to_repo(project):
    project.write({
        "tests/test_a.py": "import os, json\n", "other/thing.py": "",
    }).commit()
    assert project.select(["other/thing.py"], safety="low").tests == {}


def test_ambiguous_module_prefers_nearest(project):
    project.write({
        "a/utils.py": "", "b/utils.py": "",
        "a/test_x.py": "import utils\n", "b/test_y.py": "import utils\n",
    }).commit()
    s = project.select(["a/utils.py"], safety="low")
    assert "a/test_x.py" in s.tests and "b/test_y.py" not in s.tests
