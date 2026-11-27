def test_go_package_dependency(project):
    project.write({
        "go.mod": "module example.com/m\n\ngo 1.22\n",
        "util/util.go": "package util\n",
        "svc/svc.go": 'package svc\n\nimport (\n\t"fmt"\n\t"example.com/m/util"\n)\n',
        "svc/svc_test.go": "package svc\n",
        "other/o.go": "package other\n",
        "other/o_test.go": "package other\n",
    }).commit()
    s = project.select(["util/util.go"], safety="low")
    assert "svc/svc_test.go" in s.tests
    assert "other/o_test.go" not in s.tests


def test_go_same_package_files_are_coupled(project):
    project.write({
        "go.mod": "module m\n", "p/a.go": "package p\n", "p/b.go": "package p\n", "p/a_test.go": "package p\n",
    }).commit()
    assert "p/a_test.go" in project.select(["p/b.go"]).tests


def test_go_single_import_and_alias(project):
    project.write({
        "go.mod": "module m\n", "x/x.go": "package x\n",
        "y/y.go": 'package y\nimport foo "m/x"\n', "y/y_test.go": "package y\n",
    }).commit()
    assert "y/y_test.go" in project.select(["x/x.go"]).tests


def test_go_nested_modules(project):
    project.write({
        "go.mod": "module root\n", "sub/go.mod": "module root/sub\n",
        "sub/lib/l.go": "package lib\n", "app/a.go": 'package app\nimport "root/sub/lib"\n', "app/a_test.go": "package app\n",
    }).commit()
    assert "app/a_test.go" in project.select(["sub/lib/l.go"]).tests


def test_go_test_file_change_selects_itself(project):
    project.write({"go.mod": "module m\n", "p/p.go": "package p\n", "p/p_test.go": "package p\n"}).commit()
    s = project.select(["p/p_test.go"])
    assert s.primary("p/p_test.go").kind == "changed"
