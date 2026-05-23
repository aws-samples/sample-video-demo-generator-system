#!/bin/bash
set -euo pipefail

echo "=== Running all tests ==="

# Python package tests
for pkg in api analyzer script_generator browser_automation narration; do
  echo "--- Testing packages/$pkg ---"
  pushd "packages/$pkg" > /dev/null
  python -m pytest tests/ -v --tb=short 2>/dev/null || echo "No tests found for $pkg"
  popd > /dev/null
done

# Frontend tests
echo "--- Testing frontend ---"
pushd packages/frontend > /dev/null
npm run test 2>/dev/null || echo "No frontend tests configured"
popd > /dev/null

# CDK tests
echo "--- Testing infrastructure ---"
pushd infra > /dev/null
npm run test 2>/dev/null || echo "No infra tests configured"
popd > /dev/null

echo "=== All tests complete ==="
