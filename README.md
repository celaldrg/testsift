<p align="center"><img src="assets/banner.webp" alt="testsift: run only the tests a change can affect, and see why" width="100%"></p>

<p align="center"><b>Run only the tests a change can affect, across Python, JS/TS, Go, Rust and Java/Kotlin, and see exactly why each one was picked.</b></p>

<p align="center">
  <a href="https://github.com/celaldrg/testsift/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/celaldrg/testsift/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/celaldrg/testsift/releases/latest"><img alt="release" src="https://img.shields.io/github/v/release/celaldrg/testsift?color=ff6a3d"></a>
  <a href="LICENSE"><img alt="license" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.11%2B-3776ab">
  <img alt="zero dependencies" src="https://img.shields.io/badge/dependencies-0-brightgreen">
</p>

## Why

CI that runs *every* test on *every* change is the most common reason a pull request takes 40 minutes instead of 4. Everyone knows it, and the usual fixes all have a catch:

- **Build-system test selection** (Bazel, Nx `affected`, Gradle) needs you to model your whole repo in that tool. Most repos never will.
- **Per-language helpers** only cover one stack: [pytest-testmon](https://github.com/tarpas/pytest-testmon) is Python only, `jest --findRelatedTests` / `--changedSince` is Jest only, `go test` has no notion of "changed".
- **Hosted "predictive test selection"** products exist, but they are closed, per-seat and want your CI data.
- **Hand-written path filters** (`paths:` in a workflow) go stale and silently let regressions through.

testsift is a single zero-dependency CLI that reads your git diff, builds an import graph of the repo (no build step, no instrumentation, no coverage run), mixes in naming conventions, fixture references and the history of which tests changed together with which files, and prints the tests to run. For every test it can tell you *why* it was picked, and `testsift backtest` measures how much it would have missed on your own recent commits instead of asking you to trust it.

### Demand evidence

| Where | What people say |
| --- | --- |
| [Ask HN: What developer tool do you wish existed in 2026?](https://news.ycombinator.com/item?id=46345827) | "An LLM tool that can sit on a CI pipeline to propose what tests should be blocking. Instead of brute-force method of selecting the appropriate test suites by path or similar…" |
| [pytest-testmon](https://github.com/tarpas/pytest-testmon) | ~1k stars (checked 2026-11-27): a plugin that exists because "run only affected tests" is wanted, but it is Python-only and relies on coverage tracing |
| [Jest: `--findRelatedTests`](https://jestjs.io/docs/cli#--findrelatedtests-spaceseparatedlistofsourcefiles) and [`--onlyChanged`](https://jestjs.io/docs/cli#--onlychanged--o) | A built-in JS-only answer; nothing equivalent for Go, Rust, JVM or mixed monorepos |
| [Nx: "affected" commands](https://nx.dev/ci/features/affected) | The feature teams adopt Nx for, which needs the whole repo migrated to Nx projects |
| [Launchable / CloudBees predictive test selection](https://www.launchableinc.com/) | A commercial product category (now CloudBees Smart Tests): teams pay to skip tests |

The quote is verbatim from the HN thread; the other rows summarise each project's own documentation.

<p align="center"><img src="assets/terminal-select.webp" alt="testsift select on a polyglot demo monorepo: 4 of 12 tests, each with the import chain that selected it" width="860"></p>

The edit above touched `tax.py`, a JSON fixture, a README and a TypeScript file. testsift picks 4 of 12 tests: two through import chains (Python and TypeScript), one because `export.py` *mentions* the changed fixture, and ignores the README.

## Architecture

```
git diff ─┐                       ┌─ static    reverse reachability over the import graph (depth-tagged)
          ├─► changed files ─────►├─ naming    foo.py ↔ test_foo.py, Foo.java ↔ FooTest.java, foo.ts ↔ foo.test.ts
 config ──┘   (triggers, ignores) ├─ reference fixtures / deleted modules mentioned by name in code or tests
                                  ├─ cochange  tests that historically changed with this file (support + confidence)
 per-language resolvers           └─ fallback  safety: low | normal | paranoid for files nothing explains
 python  ast + module index
 js/ts   import/require/import()/jest.mock, tsconfig paths, workspace packages
 go      go.mod module paths, package-level coupling
 rust    mod tree, crate:: / super:: / <crate>:: paths, inline #[cfg(test)]
 jvm     package + import + same-package references (Java, Kotlin)
```

- **`repo.py`**: git plumbing, file inventory and test classification (`*_test.go`, `*.spec.ts`, `test_*.py`, `src/test/…Test.java`, Rust `tests/` and inline `#[cfg(test)]`, plus your own `test_globs`).
- **`langs/*`**: one resolver per language, each emitting `(importer → imported)` edges. Python uses `ast` with a regex fallback for files that do not parse; JS/TS strips comments and understands `tsconfig.json` `paths`/`baseUrl` (with comments and trailing commas) and workspace package names.
- **`graph.py`**: reverse reachability with parent pointers, so every selected test carries the exact chain `source → … → test`. Rust `mod x;` lines are "declaration" edges that make the parent a dependent without leaking through it.
- **`cochange.py`**: mines `git log` for files that changed together; bulk commits are ignored, thresholds are configurable.
- **`select.py`**: merges all signals, applies **trigger files** (a changed `package.json`, lockfile, `conftest.py`, CI workflow … selects every test below its directory), **ignore globs** (docs, images) and the **safety level** for files nothing maps to.
- **`backtest.py`**: replays your last N commits. History used for the co-change signal only ever comes from *older* commits, so numbers are not leaked.

## Install

```bash
# a wheel from the latest release (python 3.11+, no dependencies)
pipx install https://github.com/celaldrg/testsift/releases/download/v0.1.0/testsift-0.1.0-py3-none-any.whl

# or straight from source
pipx install git+https://github.com/celaldrg/testsift

# or a single file, no install: download testsift.pyz from the release
python3 testsift.pyz select --base origin/main
```

## Example

<p align="center"><img src="assets/demo.gif" alt="Recorded run: git status, testsift select, testsift why and the pytest output format on the demo monorepo" width="860"></p>

A real recording on the demo monorepo from `examples/` (a Python service, a TypeScript web app and a Go CLI in one repo): `select` lists the 4 affected tests with import chains, `why` shows that `test_export.py` was picked both by history (`tax.py` and that test changed together 4 times) and because `export.py` mentions the edited JSON fixture, and `-f pytest` prints exactly the arguments to hand to pytest.

## Usage

```bash
testsift select --base origin/main            # human-readable table, with the reason for each test
testsift select -f paths                      # one path per line
testsift select -f pytest | xargs pytest      # also: jest, vitest, go, cargo, maven, gradle, matrix, json
testsift run -- pytest                        # run a command on the selected tests (exit code passes through)
testsift why tests/test_invoice.py            # every reason a test was selected
testsift select --max-depth 2                 # a fast first tier: only short import chains
testsift select --staged                      # pre-commit: only what is staged
testsift graph                                # files, tests, edges, languages
testsift backtest -n 300                      # how much would it have missed on your own history?
```

Exit codes: `0` ok, `1` only with `--fail-if-empty` (nothing selected) or `why` on an unselected test, `2` usage / git / config error.

### In CI (GitHub Actions)

```yaml
- uses: actions/checkout@v4
  with: { fetch-depth: 0 }       # testsift needs the base commit and some history
- run: pipx install https://github.com/celaldrg/testsift/releases/download/v0.1.0/testsift-0.1.0-py3-none-any.whl
- run: testsift run --base origin/${{ github.base_ref }} -- pytest -q
```

Matrix of one job per affected test file:

```yaml
- id: sift
  run: echo "m=$(testsift select --base origin/main -f matrix)" >> "$GITHUB_OUTPUT"
# strategy: { matrix: ${{ fromJSON(needs.plan.outputs.m) }} }
```

### Configuration (`.testsift.toml`, optional)

```toml
[testsift]
safety = "normal"                 # low | normal | paranoid
extra_triggers = ["Taskfile.yml"] # changing these selects every test under their directory
extra_ignore = ["notes/"]
test_globs = ["e2e/**/*.js"]      # extra files to treat as tests
exclude = ["vendor/", "generated/"]
cochange_min_support = 2
cochange_min_confidence = 0.30
```

**Safety levels** decide what happens to a changed source file that no import, name, fixture reference or history entry explains: `low` runs nothing (and reports it), `normal` runs the nearest tests (same directory tree, or a `tests/<area>/…` mirror), `paranoid` runs every test of that language.

## Does it actually work? Backtest on a real repository

<p align="center"><img src="assets/terminal-backtest.webp" alt="testsift backtest on django/django: recall and share of tests run for each signal" width="820"></p>

`testsift backtest -n 300` on a 600-commit clone of [django/django](https://github.com/django/django) (commit `c896b3e5`, 865 test files): across the 126 recent commits that changed code *and* tests together, the static graph alone picks up 90% of the test files those commits edited, and the **fast tier (`--max-depth 2`) keeps 85% of them while running a median of 4.6% of the suite**. Your numbers will differ; run it on your repo.

How to read it, honestly: "recall" is a *proxy*. It asks "of the test files this commit edited, how many would testsift have picked from the code edits alone?". It is not "of the tests that would have failed". The dependency graph is the one at the checked-out commit, and it does not see dynamic dispatch, reflection, subprocess-driven tests or runtime configuration (a Rust crate whose integration tests only shell out to its binary scores low; see Limits). Keep a scheduled full run (nightly, or on merge to main) as the safety net, as you would with any test-selection tool.

## Limits

- Static analysis: dynamic imports with computed names, plugin registries, reflection, DI containers and tests that drive a binary via subprocess are invisible; co-change history and `--safety paranoid` are the mitigation.
- Python: `__init__.py` files are real edges (importing `pkg.sub` executes `pkg/__init__.py`), so a change to a widely-imported package `__init__` selects many tests. That is correct, not noise.
- Go coupling is package-level; Java/Kotlin same-package references are detected by identifier match, not by a type checker.
- No Windows CI yet; paths are handled as POSIX, git does the heavy lifting.

## Develop

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python examples/build_demo.py /tmp/shop && cd /tmp/shop && sh /path/to/testsift/examples/demo_change.sh && testsift select --base main
```

## Inspirations & credits

Ideas, not code, from [pytest-testmon](https://github.com/tarpas/pytest-testmon) (selection from what changed), Nx/Bazel "affected" graphs, and the research on history-based test prioritisation (co-change mining). All code here is original.

## License

[MIT](LICENSE) © Celalettin Durğaç
