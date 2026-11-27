#!/bin/sh
# Apply the edits used in the README demo to the repo built by build_demo.py.
set -e
printf "# round half up\n" >> services/billing/tax.py
echo '{"EUR": 1.0, "USD": 1.08}' > services/billing/fixtures/rates.json
echo "- vat rounding" >> docs/README.md
echo "export const nick = 1" >> web/src/profile.ts
