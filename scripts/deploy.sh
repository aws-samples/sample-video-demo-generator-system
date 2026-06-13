#!/bin/bash
set -euo pipefail

echo "=== Deploying Autonomous Video Demo Generator ==="

# Build frontend first
pushd packages/frontend > /dev/null
npm ci
npm run build
popd > /dev/null

# Deploy CDK stacks
pushd infra > /dev/null
npm ci
npm run build
npx cdk deploy --all --require-approval never
popd > /dev/null

echo "=== Deployment complete ==="
