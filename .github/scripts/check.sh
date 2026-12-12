#!/usr/bin/env bash
set -euo pipefail
python -m compileall -q ./*.py .github/scripts tests
for script in .github/scripts/*.sh; do
  bash -n "$script"
done
python .github/scripts/audit_repo.py
python -m unittest discover -s tests -v
