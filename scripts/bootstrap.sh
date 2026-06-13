#!/bin/bash
# Bootstrap script — provisions AVDG end-to-end into the caller's AWS account.
#
# Usage:
#   bash scripts/bootstrap.sh
#
# What it does:
#   1. Verifies prerequisites (AWS CLI, CDK, Node, Python, AgentCore SDK)
#   2. Verifies Bedrock model access for Claude
#   3. cdk bootstrap (idempotent — skips if already bootstrapped)
#   4. Builds frontend + infra
#   5. Initial cdk deploy of all stacks (with empty AgentCore IDs — that
#      stack synthesizes; browser_automation Lambda fails until step 6)
#   6. scripts/setup-agentcore.sh — creates AgentCore Browser + Runtime
#   7. Reads CDN outputs, updates cdk.json with domains + AgentCore IDs
#   8. Re-deploys compute + api + frontend with the populated context
#   9. Generates a 40-byte API key, computes its SHA-256, seeds the
#      Secrets Manager secret with the hash, and prints the API key
#      ONCE to stdout (the only place it's ever shown — save it).
#
# Outputs:
#   - APP URL (CloudFront app distribution)
#   - VIDEO URL (CloudFront video distribution)
#   - API_KEY (printed once; not stored anywhere)
#
# This script is idempotent. Re-running it after a partial failure picks
# up where you left off.

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT"

REGION="${AWS_REGION:-us-east-1}"
APP_NAME="${APP_NAME:-avdg}"

bold() { printf '\033[1m%s\033[0m\n' "$*"; }
info() { printf '  %s\n' "$*"; }
warn() { printf '  \033[33m⚠\033[0m  %s\n' "$*"; }
fail() { printf '  \033[31m✗\033[0m  %s\n' "$*" >&2; exit 1; }
pass() { printf '  \033[32m✓\033[0m  %s\n' "$*"; }

bold "=== AVDG Bootstrap ==="
echo ""

# ---- Step 1: Prerequisites ----
bold "[1/9] Checking prerequisites"

command -v aws >/dev/null   || fail "aws CLI not found. Install from https://aws.amazon.com/cli/"
command -v node >/dev/null  || fail "node not found. Install Node.js 20+."
command -v npm >/dev/null   || fail "npm not found."
command -v python3 >/dev/null || fail "python3 not found. Install Python 3.12+."
pass "CLI tools present"

NODE_MAJOR=$(node -v | sed -E 's/v([0-9]+).*/\1/')
[ "$NODE_MAJOR" -ge 20 ] || fail "Node.js >=20 required, found $(node -v)"
pass "Node.js $(node -v)"

PY_MINOR=$(python3 -c 'import sys; print(sys.version_info[1])')
[ "$PY_MINOR" -ge 12 ] || fail "Python 3.12+ required, found python3.$PY_MINOR"
pass "Python $(python3 --version | cut -d' ' -f2)"

ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text 2>/dev/null) \
    || fail "AWS credentials not configured. Run 'aws configure' or assume a role first."
pass "AWS account: $ACCOUNT_ID  region: $REGION"

# AgentCore Python SDK is needed for setup-agentcore.sh
python3 -c 'import bedrock_agentcore_starter_toolkit' 2>/dev/null \
    || warn "bedrock-agentcore-starter-toolkit not installed. We'll install it before step 6."

echo ""

# ---- Step 2: Bedrock model access ----
bold "[2/9] Verifying Bedrock model access"
MODEL_LIST=$(aws bedrock list-foundation-models \
    --region "$REGION" \
    --query 'modelSummaries[?contains(modelId, `claude`)].modelId' \
    --output text 2>/dev/null || echo "")
if [ -z "$MODEL_LIST" ]; then
    warn "Could not list Bedrock foundation models. Make sure you've enabled Claude model access in the Bedrock console for region $REGION."
    warn "https://console.aws.amazon.com/bedrock/home?region=$REGION#/modelaccess"
else
    pass "Claude models discoverable in $REGION"
fi
echo ""

# ---- Step 3: CDK bootstrap ----
bold "[3/9] CDK bootstrap"
if aws cloudformation describe-stacks --stack-name CDKToolkit --region "$REGION" >/dev/null 2>&1; then
    pass "CDKToolkit stack already exists"
else
    info "Running cdk bootstrap aws://$ACCOUNT_ID/$REGION ..."
    (cd infra && npx cdk bootstrap "aws://$ACCOUNT_ID/$REGION")
    pass "CDK bootstrapped"
fi
echo ""

# ---- Step 4: Install + build ----
bold "[4/9] Installing dependencies and building"
(cd packages/frontend && npm install --silent && npm run build)
pass "Frontend built"
(cd infra && npm install --silent && npm run build)
pass "Infra built"
echo ""

# ---- Step 5: First deploy (storage / messaging / security / compute / api / cdn / frontend / monitoring) ----
bold "[5/9] First deploy — all stacks"
info "AgentCore IDs are still empty; browser_automation Lambda will fail until step 6."
(cd infra && npx cdk deploy --all --require-approval never)
pass "All stacks deployed"
echo ""

# ---- Step 6: AgentCore Browser + Runtime ----
bold "[6/9] AgentCore setup"
if ! python3 -c 'import bedrock_agentcore_starter_toolkit' 2>/dev/null; then
    info "Installing bedrock-agentcore-starter-toolkit ..."
    pip install --quiet bedrock-agentcore-starter-toolkit
fi
APP_NAME="$APP_NAME" AWS_REGION="$REGION" ACCOUNT_ID="$ACCOUNT_ID" \
    bash scripts/setup-agentcore.sh
pass "AgentCore browser + runtime ready"
echo ""

# ---- Step 7: Capture CDN outputs and AgentCore IDs into cdk.json ----
bold "[7/9] Capturing deployment outputs into cdk.json"
APP_URL=$(aws cloudformation describe-stacks --stack-name "$APP_NAME-cdn" --region "$REGION" \
    --query 'Stacks[0].Outputs[?OutputKey==`AppDistributionUrl`].OutputValue' --output text)
VIDEO_URL=$(aws cloudformation describe-stacks --stack-name "$APP_NAME-cdn" --region "$REGION" \
    --query 'Stacks[0].Outputs[?OutputKey==`VideoDistributionUrl`].OutputValue' --output text)
VIDEO_DOMAIN=${VIDEO_URL#https://}

# AgentCore IDs come from the script's stdout in step 6; rather than parsing
# we read them back from the deployed Lambda's env vars (set by setup-agentcore).
BROWSER_ID=$(aws lambda get-function-configuration --function-name "$APP_NAME-browser-automation" \
    --region "$REGION" --query 'Environment.Variables.AGENTCORE_BROWSER_ID' --output text 2>/dev/null || echo "")
RUNTIME_ARN=$(aws lambda get-function-configuration --function-name "$APP_NAME-browser-automation" \
    --region "$REGION" --query 'Environment.Variables.AGENTCORE_RUNTIME_ARN' --output text 2>/dev/null || echo "")

# Fail fast if the AgentCore IDs were not populated. Otherwise the next
# step would silently re-deploy with empty context, leaving the system
# in the same broken state with no error surfaced to the operator.
if [ -z "$BROWSER_ID" ] || [ "$BROWSER_ID" = "None" ]; then
    fail "Could not retrieve AGENTCORE_BROWSER_ID from $APP_NAME-browser-automation Lambda config. Did setup-agentcore.sh succeed?"
fi
if [ -z "$RUNTIME_ARN" ] || [ "$RUNTIME_ARN" = "None" ]; then
    fail "Could not retrieve AGENTCORE_RUNTIME_ARN from $APP_NAME-browser-automation Lambda config. Did setup-agentcore.sh succeed?"
fi

python3 - <<EOF
import json, pathlib
p = pathlib.Path("infra/cdk.json")
d = json.loads(p.read_text())
ctx = d.setdefault("context", {})
ctx["corsAllowedOrigin"] = "$APP_URL"
ctx["corsAllowedOrigins"] = ["$APP_URL"]
ctx["videoDistributionDomain"] = "$VIDEO_DOMAIN"
ctx["agentCoreBrowserId"] = "$BROWSER_ID"
ctx["agentCoreRuntimeArn"] = "$RUNTIME_ARN"
p.write_text(json.dumps(d, indent=2) + "\n")
EOF
pass "cdk.json updated:"
info "  corsAllowedOrigin       = $APP_URL"
info "  videoDistributionDomain = $VIDEO_DOMAIN"
info "  agentCoreBrowserId      = $BROWSER_ID"
info "  agentCoreRuntimeArn     = $RUNTIME_ARN"
echo ""

# ---- Step 8: Re-deploy compute + api + frontend ----
bold "[8/9] Re-deploying compute, api, frontend with populated context"
(cd infra && npx cdk deploy "$APP_NAME-compute" "$APP_NAME-api" "$APP_NAME-frontend" --require-approval never)
pass "Re-deploy complete"
echo ""

# ---- Step 9: Provision API key + secret ----
bold "[9/9] Provisioning API key"
SECRET_ARN=$(aws cloudformation describe-stacks --stack-name "$APP_NAME-storage" --region "$REGION" \
    --query 'Stacks[0].Outputs[?OutputKey==`ApiKeyHashSecretArn`].OutputValue' --output text)

# Use the API Gateway-generated key (so the Usage Plan and the Secret stay in sync).
# get-api-keys without --include-values returns only metadata; we just need
# the id here so we can fetch the single key's value with --include-value
# below — passing --include-values to the list call would over-expose every
# API key in the account in the response payload.
API_KEY_ID=$(aws apigateway get-api-keys --region "$REGION" \
    --query "items[?name=='$APP_NAME-api-key'].id | [0]" --output text 2>/dev/null || echo "")
if [ -z "$API_KEY_ID" ] || [ "$API_KEY_ID" = "None" ]; then
    fail "Could not find API key '$APP_NAME-api-key'. Was the api-stack deploy successful?"
fi
API_KEY=$(aws apigateway get-api-key --api-key "$API_KEY_ID" --include-value --region "$REGION" \
    --query 'value' --output text)
# Hash with Python (already a verified prerequisite of this script). ``shasum``
# ships with macOS but is missing on many Linux distros (Alpine, minimal
# Debian); ``sha256sum`` is in coreutils on most Linux but absent on macOS.
# Avoid the ``<<<`` herestring — it appends a trailing newline that would
# change the hash.
HASH=$(printf '%s' "$API_KEY" | python3 -c \
    'import hashlib, sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())')

aws secretsmanager put-secret-value \
    --secret-id "$SECRET_ARN" \
    --secret-string "{\"apiKeyHash\":\"$HASH\"}" \
    --region "$REGION" \
    --query VersionId --output text >/dev/null
pass "API_KEY_HASH secret seeded: $SECRET_ARN"
echo ""

bold "=== Bootstrap complete ==="
echo ""
echo "  App URL:   $APP_URL"
echo "  Video URL: $VIDEO_URL"
echo ""
echo "  API key (use as 'x-api-key' header — save this, it is not stored anywhere by AVDG):"
echo "    $API_KEY"
echo ""
echo "  Test:"
echo "    curl -H 'x-api-key: $API_KEY' $APP_URL/api/health"
echo ""
