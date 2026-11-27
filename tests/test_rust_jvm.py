def test_rust_mod_and_crate_paths(project):
    project.write({
        "Cargo.toml": '[package]\nname = "my-crate"\nversion = "0.1.0"\n',
        "src/lib.rs": "pub mod parser;\npub mod render;\n",
        "src/parser.rs": "pub fn p() {}\n",
        "src/render.rs": "use crate::parser::p;\npub fn r() { p(); }\n",
        "tests/parse.rs": "use my_crate::parser::p;\n",
        "tests/other.rs": "fn main() {}\n",
    }).commit()
    s = project.select(["src/parser.rs"], safety="low")
    assert "tests/parse.rs" in s.tests and "tests/other.rs" not in s.tests


def test_rust_inline_tests_selected_with_dependencies(project):
    project.write({
        "Cargo.toml": '[package]\nname = "c"\n',
        "src/lib.rs": "mod a;\nmod b;\n",
        "src/a.rs": "pub fn a(){}\n",
        "src/b.rs": "use crate::a::a;\n#[cfg(test)]\nmod tests { #[test] fn t(){} }\n",
    }).commit()
    s = project.select(["src/a.rs"], safety="low")
    assert "src/b.rs" in s.tests


def test_rust_super_paths(project):
    project.write({
        "Cargo.toml": '[package]\nname = "c"\n',
        "src/lib.rs": "mod a;\n", "src/a/mod.rs": "mod b;\npub fn f(){}\n",
        "src/a/b.rs": "use super::f;\n#[cfg(test)] mod t {}\n",
    }).commit()
    assert "src/a/b.rs" in project.select(["src/a/mod.rs"], safety="low").tests


def test_java_import_and_same_package(project):
    project.write({
        "src/main/java/a/Svc.java": "package a;\npublic class Svc {}\n",
        "src/main/java/a/Repo.java": "package a;\npublic class Repo { Svc s; }\n",
        "src/main/java/b/Other.java": "package b;\nimport a.Svc;\nclass Other {}\n",
        "src/test/java/b/OtherTest.java": "package b;\nclass OtherTest { Other o; }\n",
        "src/test/java/a/RepoTest.java": "package a;\nclass RepoTest { Repo r; }\n",
        "src/test/java/c/LonelyTest.java": "package c;\nclass LonelyTest {}\n",
    }).commit()
    s = project.select(["src/main/java/a/Svc.java"], safety="low")
    assert {"src/test/java/b/OtherTest.java", "src/test/java/a/RepoTest.java"} <= set(s.tests)
    assert "src/test/java/c/LonelyTest.java" not in s.tests


def test_kotlin_wildcard_import(project):
    project.write({
        "src/main/kotlin/x/A.kt": "package x\nclass A\n",
        "src/test/kotlin/y/BTest.kt": "package y\nimport x.*\nclass BTest\n",
    }).commit()
    assert "src/test/kotlin/y/BTest.kt" in project.select(["src/main/kotlin/x/A.kt"]).tests
