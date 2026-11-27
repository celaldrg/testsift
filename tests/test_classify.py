import pytest

from testsift.repo import classify


@pytest.mark.parametrize("path,lang,test", [
    ("pkg/mod.py", "python", False),
    ("tests/test_mod.py", "python", True),
    ("tests/mod_test.py", "python", True),
    ("tests/conftest.py", "python", False),
    ("app/tests.py", "python", True),
    ("src/a.ts", "js", False),
    ("src/a.test.ts", "js", True),
    ("src/a.spec.jsx", "js", True),
    ("src/__tests__/a.js", "js", True),
    ("src/__tests__/helpers.js", "js", False),
    ("test/cwd.js", "js", True),
    ("test/fixtures/a.js", "js", False),
    ("test/index.js", "js", False),
    ("pkg/a.go", "go", False),
    ("pkg/a_test.go", "go", True),
    ("src/lib.rs", "rust", False),
    ("tests/api.rs", "rust", True),
    ("tests/api/main.rs", "rust", True),
    ("src/a/B.java", "jvm", False),
    ("src/test/java/a/BTest.java", "jvm", True),
    ("src/test/java/a/TestB.java", "jvm", True),
    ("src/test/java/a/Support.java", "jvm", False),
    ("src/test/kotlin/a/BTests.kt", "jvm", True),
    ("README.md", None, False),
    ("data/x.json", None, False),
])
def test_classify(path, lang, test):
    n = classify(path)
    assert (n.lang, n.is_test) == (lang, test)


def test_rust_inline_tests_detected():
    n = classify("src/x.rs", lambda p: "fn a(){}\n#[cfg(test)]\nmod t {}")
    assert n.is_test and n.inline_test and n.is_source
    assert not classify("src/x.rs", lambda p: "fn a(){}").is_test
