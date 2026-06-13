#!/bin/bash
# Setup AgentCore Browser + Runtime + Gateway for the demo video generator.
# This script:
# 1. Creates an AgentCore Browser tool with recording enabled
# 2. Deploys the browser automation agent to AgentCore Runtime
# 3. Updates the Lambda shim with the runtime ARN
# 4. Creates an AgentCore Gateway with the agent as a target
#
# Prerequisites:
# - AWS credentials configured (us-east-1)
# - pip install bedrock-agentcore-starter-toolkit
# - The IAM execution role for AgentCore Browser must exist (created by CDK)

set -euo pipefail

REGION="${AWS_REGION:-us-east-1}"
ACCOUNT_ID="${ACCOUNT_ID:-$(aws sts get-caller-identity --query Account --output text 2>/dev/null)}"
if [ -z "${ACCOUNT_ID}" ]; then
    echo "ERROR: ACCOUNT_ID not set and 'aws sts get-caller-identity' failed."
    echo "Set credentials (e.g. 'aws configure' or assume a role) and retry."
    exit 1
fi
APP_NAME="${APP_NAME:-avdg}"
VIDEOS_BUCKET="${APP_NAME}-videos-${ACCOUNT_ID}"
BROWSER_ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/${APP_NAME}-agentcore-browser-role"
AGENT_DIR="$(cd "$(dirname "$0")/../packages/browser_automation" && pwd)"
LAMBDA_NAME="${APP_NAME}-browser-automation"

echo "=== AgentCore Setup ==="
echo "Region: ${REGION}"
echo "Account: ${ACCOUNT_ID}"
echo "Videos Bucket: ${VIDEOS_BUCKET}"
echo "Agent Dir: ${AGENT_DIR}"
echo ""

# Step 1: Create AgentCore Browser with recording
echo "--- Step 1: Creating AgentCore Browser ---"
BROWSER_ID=$(python3 - <<'PYEOF'
import boto3, uuid, os, json, sys

region = os.environ.get("AWS_REGION", "us-east-1")
account = os.environ.get("ACCOUNT_ID", "").strip()
if not account:
    sts = boto3.client("sts", region_name=region)
    account = sts.get_caller_identity()["Account"]
app_name = os.environ.get("APP_NAME", "avdg")
bucket = f"{app_name}-videos-{account}"
role_arn = f"arn:aws:iam::{account}:role/{app_name}-agentcore-browser-role"

client = boto3.client("bedrock-agentcore-control", region_name=region)

# Check if browser already exists
try:
    resp = client.list_browsers()
    for b in resp.get("browsers", resp.get("browserSummaries", [])):
        name = b.get("name", b.get("browserName", ""))
        if name == f"{app_name}_browser":
            bid = b.get("browserId") or b.get("browserIdentifier") or b.get("browserArn", "").split("/")[-1]
            print(bid)
            sys.exit(0)
except Exception as e:
    print(f"Warning listing browsers: {e}", file=sys.stderr)

# Create new browser
try:
    resp = client.create_browser(
        name=f"{app_name}_browser",
        description="Managed Chrome browser for demo video recording",
        networkConfiguration={"networkMode": "PUBLIC"},
        executionRoleArn=role_arn,
        clientToken=str(uuid.uuid4()),
        recording={
            "enabled": True,
            "s3Location": {
                "bucket": bucket,
                "prefix": "browser-recordings"
            }
        },
    )
    browser_id = resp.get("browserId") or resp.get("browserIdentifier", "")
    print(browser_id)
except client.exceptions.ConflictException:
    # Already exists — get it by name
    print(f"Browser already exists, fetching...", file=sys.stderr)
    resp = client.get_browser(browserIdentifier=f"{app_name}_browser")
    bid = resp.get("browserId") or resp.get("browserIdentifier") or ""
    if not bid:
        # Try the name as the ID
        bid = f"{app_name}_browser"
    print(bid)
except Exception as e:
    print(f"Error creating browser: {e}", file=sys.stderr)
    # Use the name as fallback
    print(f"{app_name}_browser")
PYEOF
)

echo "Browser ID: ${BROWSER_ID}"
echo ""

# Step 2: Deploy browser automation agent to AgentCore Runtime
echo "--- Step 2: Deploying to AgentCore Runtime ---"
cd "${AGENT_DIR}"

# Configure the agent
agentcore configure \
    --entrypoint src/agentcore_app.py \
    --name "${APP_NAME}_browser_agent" \
    --requirements-file requirements-agentcore.txt \
    --region "${REGION}" \
    --disable-memory \
    --non-interactive

# Deploy
agentcore deploy

echo "Agent deployed. Checking status..."
agentcore status

# Get the runtime ARN from the config file
RUNTIME_ARN=$(python3 -c "
import yaml, sys
try:
    with open('.bedrock_agentcore.yaml') as f:
        cfg = yaml.safe_load(f)
    arn = cfg.get('bedrock_agentcore', {}).get('agent_runtime_arn', '')
    if not arn:
        arn = cfg.get('bedrock_agentcore', {}).get('runtime_arn', '')
    print(arn)
except Exception as e:
    print('', file=sys.stderr)
    print(f'Warning: {e}', file=sys.stderr)
" 2>/dev/null || echo "")

if [ -z "${RUNTIME_ARN}" ]; then
    echo "Warning: Could not extract runtime ARN from config. The Lambda will discover it at runtime."
else
    echo "Runtime ARN: ${RUNTIME_ARN}"
fi
echo ""

# Step 3: Update Lambda with runtime ARN and browser ID
echo "--- Step 3: Updating Lambda environment ---"
if [ -n "${RUNTIME_ARN}" ]; then
    # Get current env vars and merge
    CURRENT_ENV=$(aws lambda get-function-configuration \
        --function-name "${LAMBDA_NAME}" \
        --query 'Environment.Variables' \
        --output json 2>/dev/null || echo "{}")

    # Add our new vars
    UPDATED_ENV=$(python3 -c "
import json, sys
env = json.loads('''${CURRENT_ENV}''')
env['AGENTCORE_RUNTIME_ARN'] = '${RUNTIME_ARN}'
env['AGENTCORE_BROWSER_ID'] = '${BROWSER_ID}'
print(json.dumps({'Variables': env}))
")

    aws lambda update-function-configuration \
        --function-name "${LAMBDA_NAME}" \
        --environment "${UPDATED_ENV}" \
        --query 'FunctionName' --output text

    echo "Lambda ${LAMBDA_NAME} updated with AGENTCORE_RUNTIME_ARN and AGENTCORE_BROWSER_ID"
fi
echo ""

# Step 4: Create AgentCore Gateway (optional)
echo "--- Step 4: Creating AgentCore Gateway ---"
agentcore gateway create-mcp-gateway \
    --name "${APP_NAME}_browser_gateway" \
    --region "${REGION}" 2>/dev/null || echo "Gateway creation skipped (may already exist or not supported)"

echo ""
echo "=== Setup Complete ==="
echo "Browser ID: ${BROWSER_ID}"
echo "Runtime ARN: ${RUNTIME_ARN:-<will be discovered at runtime>}"
echo "Lambda: ${LAMBDA_NAME}"
echo ""
echo "To test the agent:"
echo "  agentcore invoke '{\"prompt\": \"test\", \"requestId\": \"test-1\", \"steps\": []}'"
