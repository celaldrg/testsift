import pytest

from testsift.config import Config, ConfigError


def test_defaults(tmp_path):
    c = Config.load(tmp_path)
    assert c.safety == "normal" and "package.json" in c.triggers


def test_load_and_extend(tmp_path):
    (tmp_path / ".testsift.toml").write_text('[testsift]\nsafety = "paranoid"\nextra_ignore = ["notes/"]\nextra_triggers = ["Taskfile.yml"]\ncochange_min_support = 3\n')
    c = Config.load(tmp_path)
    assert c.safety == "paranoid" and "notes/" in c.ignore and "*.md" in c.ignore
    assert "Taskfile.yml" in c.triggers and c.cochange_min_support == 3


@pytest.mark.parametrize("text,msg", [
    ("[testsift]\nsafty = 'low'\n", "unknown key"),
    ("[testsift]\nsafety = 'wild'\n", "safety must be"),
    ("[testsift]\nignore = 'x'\n", "list of strings"),
    ("[testsift]\ncochange_min_confidence = 7\n", "between 0 and 1"),
    ("[testsift\n", ".testsift.toml"),
    ("[testsift]\ncochange_commits = 'many'\n", "expected int"),
])
def test_errors(tmp_path, text, msg):
    (tmp_path / ".testsift.toml").write_text(text)
    with pytest.raises(ConfigError, match=msg):
        Config.load(tmp_path)


def test_test_globs_make_extra_tests(project):
    project.write({"e2e/flow.js": "", "src/a.js": ""}).commit()
    repo = project.repo(test_globs=["e2e/**"])
    assert repo.tests == ["e2e/flow.js"]
