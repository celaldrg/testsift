from testsift import backtest
from testsift.cochange import CoChange
from testsift.graph import Graph


def test_history_signal_never_sees_the_future(project):
    # The only link between alpha.py and test_zeta.py is that they change together, from commit 2 on.
    project.write({"alpha.py": "0", "test_zeta.py": "0", "zzz_unrelated.py": "0"}).commit()
    for i in range(1, 6):
        project.write({"alpha.py": str(i), "test_zeta.py": str(i)}).commit(f"c{i}")
    repo = project.repo()
    res = backtest.run(repo, Graph.build(repo), repo.config, 5)
    by = {v.name: v for v in res.variants}
    # support 1 (the initial commit) is below min_support 2, so only the first evaluated commit is missed
    assert by["+ history (all)"].recall == 0.8
    assert by["static imports"].recall == 0.0


def test_commits_with_triggers_are_skipped(project):
    project.write({"pyproject.toml": "0", "a.py": "0", "test_a.py": "0"}).commit()
    project.write({"pyproject.toml": "1", "a.py": "1", "test_a.py": "1"}).commit("trig")
    repo = project.repo()
    res = backtest.run(repo, Graph.build(repo), repo.config, 1)
    assert res.commits_evaluated == 0 and res.commits_skipped == 1


def test_cochange_counts_and_thresholds(project):
    project.write({"s.py": "0", "test_s.py": "0"}).commit()
    cc = CoChange(project.repo())
    for _ in range(3):
        cc.add_commit(["s.py", "test_s.py"])
    cc.add_commit(["s.py"])
    (t, support, conf), = cc.query("s.py", 2, 0.5)
    assert (t, support, conf) == ("test_s.py", 3, 0.75)
    assert cc.query("s.py", 4, 0.1) == []
    assert cc.query("s.py", 1, 0.9) == []
    assert cc.query("never.py", 1, 0.0) == []
