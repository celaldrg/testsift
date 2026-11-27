def test_relative_ts_imports(project):
    project.write({
        "src/a.ts": "export const a = 1\n",
        "src/b.ts": "import { a } from './a'\nexport const b = a\n",
        "src/b.test.ts": "import { b } from './b'\n",
        "src/c.test.ts": "import {x} from './zzz'\n",
    }).commit()
    s = project.select(["src/a.ts"])
    assert s.primary("src/b.test.ts").chain == ["src/a.ts", "src/b.ts", "src/b.test.ts"]
    assert "src/c.test.ts" not in s.tests


def test_js_extension_swap_and_index(project):
    project.write({
        "src/lib/index.ts": "export {}\n", "src/x.ts": "import './lib/index.js'\n",
        "src/x.test.ts": "import './x.js'\n",
    }).commit()
    assert "src/x.test.ts" in project.select(["src/lib/index.ts"]).tests


def test_directory_index_import(project):
    project.write({
        "src/util/index.js": "", "src/t.test.js": "const u = require('./util')\n",
    }).commit()
    assert "src/t.test.js" in project.select(["src/util/index.js"]).tests


def test_comments_are_ignored(project):
    project.write({
        "alpha.js": "", "alpha.test.js": "// import './alpha'\n/* require('./alpha') */\n",
    }).commit()
    s = project.select(["alpha.js"], safety="low")
    assert s.primary("alpha.test.js").kind == "naming"  # only the naming rule, never a static edge
    assert all(r.kind != "static" for r in s.tests["alpha.test.js"])


def test_dynamic_import_and_jest_mock(project):
    project.write({
        "m/a.js": "", "m/b.js": "", "t/x.test.js": "jest.mock('../m/a')\nconst b = await import('../m/b')\n",
    }).commit()
    s = project.select(["m/a.js", "m/b.js"])
    assert s.tests["t/x.test.js"]


def test_tsconfig_paths_alias(project):
    project.write({
        "tsconfig.json": '{ // comment\n "compilerOptions": { "baseUrl": ".", "paths": { "@app/*": ["src/*"], }, } }',
        "src/svc/user.ts": "export {}\n",
        "tests/user.test.ts": "import '@app/svc/user'\n",
    }).commit()
    assert "tests/user.test.ts" in project.select(["src/svc/user.ts"]).tests


def test_workspace_package_import(project):
    project.write({
        "packages/core/package.json": '{"name": "@acme/core"}',
        "packages/core/src/index.ts": "export {}\n",
        "packages/ui/src/button.test.ts": "import '@acme/core'\n",
    }).commit()
    assert "packages/ui/src/button.test.ts" in project.select(["packages/core/src/index.ts"]).tests


def test_type_only_and_reexport(project):
    project.write({
        "a.ts": "export type A = 1\n", "b.ts": "export * from './a'\n", "b.test.ts": "import type { A } from './b'\n",
    }).commit()
    assert "b.test.ts" in project.select(["a.ts"]).tests
