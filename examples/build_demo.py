#!/usr/bin/env python3
"""Create a small polyglot monorepo with git history to try testsift on.

    python3 examples/build_demo.py /tmp/shop && cd /tmp/shop && testsift select --base main
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

FILES: dict[str, str] = {
    # ---- Python: billing
    "services/billing/__init__.py": "",
    "services/billing/currency.py": "RATES = {'EUR': 1.0, 'USD': 1.08}\n\ndef convert(amount, cur):\n    return amount * RATES[cur]\n",
    "services/billing/tax.py": "from services.billing.currency import convert\n\ndef vat(amount, cur='EUR'):\n    return round(convert(amount, cur) * 0.2, 2)\n",
    "services/billing/invoice.py": "from services.billing import tax\n\ndef total(lines):\n    return sum(a + tax.vat(a) for a in lines)\n",
    "services/billing/export.py": "import json\nfrom pathlib import Path\n\ndef load_rates():\n    return json.loads(Path('services/billing/fixtures/rates.json').read_text())\n",
    "services/billing/fixtures/rates.json": '{"EUR": 1.0}\n',
    "services/billing/tests/test_tax.py": "from services.billing.tax import vat\n\ndef test_vat():\n    assert vat(100) == 20\n",
    "services/billing/tests/test_invoice.py": "from services.billing.invoice import total\n\ndef test_total():\n    assert total([100]) == 120\n",
    "services/billing/tests/test_export.py": "from services.billing.export import load_rates\n",
    "services/billing/tests/test_currency.py": "from services.billing.currency import convert\n",
    # ---- Python: users
    "services/users/__init__.py": "",
    "services/users/models.py": "class User:\n    def __init__(self, name):\n        self.name = name\n",
    "services/users/auth.py": "from services.users.models import User\n\ndef login(name):\n    return User(name)\n",
    "services/users/tests/test_auth.py": "from services.users.auth import login\n",
    "services/users/tests/test_models.py": "from services.users.models import User\n",
    # ---- TypeScript web
    "tsconfig.json": '{ "compilerOptions": { "baseUrl": ".", "paths": { "@web/*": ["web/src/*"] } } }\n',
    "web/src/format.ts": "export const eur = (n: number) => `€${n.toFixed(2)}`\n",
    "web/src/cart.ts": "import { eur } from '@web/format'\nexport const label = (n: number) => eur(n)\n",
    "web/src/checkout.ts": "import { label } from './cart'\nexport const pay = (n: number) => label(n)\n",
    "web/src/format.test.ts": "import { eur } from './format'\n",
    "web/src/checkout.test.ts": "import { pay } from './checkout'\n",
    "web/src/profile.ts": "export const profile = () => ({})\n",
    "web/src/profile.test.ts": "import { profile } from './profile'\n",
    # ---- Go CLI
    "cli/go.mod": "module example.com/shop/cli\n\ngo 1.22\n",
    "cli/internal/price/price.go": "package price\n\nfunc Cents(f float64) int { return int(f * 100) }\n",
    "cli/internal/price/price_test.go": "package price\n\nimport \"testing\"\n\nfunc TestCents(t *testing.T) {}\n",
    "cli/cmd/shop/main.go": 'package main\n\nimport "example.com/shop/cli/internal/price"\n\nfunc main() { _ = price.Cents(1) }\n',
    "cli/cmd/shop/main_test.go": "package main\n\nimport \"testing\"\n\nfunc TestMain(t *testing.T) {}\n",
    "cli/internal/log/log.go": "package log\n",
    "cli/internal/log/log_test.go": "package log\n\nimport \"testing\"\n\nfunc TestLog(t *testing.T) {}\n",
    "docs/README.md": "# Shop\n",
}


def git(root: Path, *args: str) -> None:
    env = {**os.environ, "GIT_AUTHOR_NAME": "demo", "GIT_AUTHOR_EMAIL": "",
           "GIT_COMMITTER_NAME": "demo", "GIT_COMMITTER_EMAIL": ""}
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, env=env)


def write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


def main(dest: str) -> None:
    root = Path(dest)
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q", "-b", "main")
    write(root, FILES)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "initial import")
    # a few commits that teach the history signal: tax.py and test_export.py keep changing together
    for i in range(1, 4):
        write(root, {"services/billing/tax.py": FILES["services/billing/tax.py"] + f"# rule {i}\n",
                     "services/billing/tests/test_export.py": FILES["services/billing/tests/test_export.py"] + f"# case {i}\n"})
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", f"tax rule {i}")
    git(root, "checkout", "-q", "-b", "feature/vat-rounding")
    print(f"demo repo ready in {root}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "demo-repo")
