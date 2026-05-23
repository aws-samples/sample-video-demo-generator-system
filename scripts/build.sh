#!/bin/bash
set -euo pipefail

echo "=== Building Autonomous Video Demo Generator ==="

# Python packages — install deps and run checks
for pkg in api analyzer script_generator browser_automation narration; do
  echo "--- Building packages/$pkg ---"
  pushd "packages/$pkg" > /dev/null
  python -m pip install -r requirements.txt -q
  python -m ruff check src/
  python -m mypy src/ --ignore-missing-imports
  popd > /dev/null
done

# Frontend
echo "--- Building frontend ---"
pushd packages/frontend > /dev/null
npm ci
npm run build
popd > /dev/null

# CDK
echo "--- Building infrastructure ---"
pushd infra > /dev/null
npm ci
npm run build
popd > /dev/null

echo "=== Build complete ==="
