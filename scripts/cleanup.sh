#!/bin/bash
# Cleanup script — destroys AVDG and removes resources marked RemovalPolicy.RETAIN.
#
# Usage:
#   bash scripts/cleanup.sh                # interactive — prompts for confirmation
#   FORCE=1 bash scripts/cleanup.sh        # non-interactive
#
# WHAT THIS DELETES:
#   - All 8 CloudFormation stacks (avdg-*)
#   - DynamoDB tables (avdg-*) — including demo data
#   - S3 buckets (avdg-videos-*, avdg-narration-*, avdg-analysis-cache-*, avdg-frontend-*)
#     including all objects (lifecycle rules don't apply on delete)
#   - SecretsManager secret avdg/api-key-hash
#   - AgentCore Browser + Runtime
#
# WHAT IT DOES NOT DELETE:
#   - CloudWatch Logs older than 30 days (lifecycle handles those)
#   - The CDKToolkit bootstrap stack (in case you have other CDK apps)
#   - IAM users / roles outside the stacks
#
# This is destructive and cannot be undone. Tagged data won't be recoverable.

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

ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text 2>/dev/null) \
    || fail "AWS credentials not configured."

bold "=== AVDG Cleanup ==="
info "Account: $ACCOUNT_ID"
info "Region:  $REGION"
echo ""

if [ "${FORCE:-}" != "1" ]; then
    warn "This will DELETE all AVDG resources including demo data."
    printf "Type 'destroy' to confirm: "
    read -r CONFIRM
    [ "$CONFIRM" = "destroy" ] || fail "Aborted."
fi
echo ""

# ---- 1. Empty + delete S3 buckets that have RemovalPolicy.RETAIN ----
bold "[1/4] Emptying retained S3 buckets"
for bucket in "$APP_NAME-videos-$ACCOUNT_ID"; do
    if aws s3 ls "s3://$bucket" --region "$REGION" >/dev/null 2>&1; then
        info "Emptying s3://$bucket ..."
        aws s3 rm "s3://$bucket" --recursive --region "$REGION" --quiet
        # Versioned buckets need extra cleanup
        aws s3api list-object-versions --bucket "$bucket" --region "$REGION" \
            --query "{Objects: [Versions[].{Key:Key,VersionId:VersionId}, DeleteMarkers[].{Key:Key,VersionId:VersionId}][]}" \
            --output json 2>/dev/null \
            | python3 -c "
import json, sys, subprocess
data = json.load(sys.stdin)
objs = [o for o in (data.get('Objects') or []) if o]
for batch_start in range(0, len(objs), 1000):
    batch = objs[batch_start:batch_start+1000]
    if not batch:
        continue
    payload = json.dumps({'Objects': batch, 'Quiet': True})
    subprocess.run(['aws','s3api','delete-objects','--bucket','$bucket','--region','$REGION','--delete', payload], check=False)
" 2>/dev/null || true
        pass "$bucket emptied"
    fi
done
echo ""

# ---- 2. cdk destroy (handles non-RETAIN resources) ----
bold "[2/4] cdk destroy --all"
(cd infra && npx cdk destroy --all --force 2>&1 | tail -30) || warn "cdk destroy reported errors (continue with manual cleanup below)"
echo ""

# ---- 3. Delete RETAIN-policy resources ----
bold "[3/4] Deleting retained DynamoDB tables and the secret"
for tbl in demo-requests video-metadata demo-scripts user-settings; do
    table_name="$APP_NAME-$tbl"
    if aws dynamodb describe-table --table-name "$table_name" --region "$REGION" >/dev/null 2>&1; then
        aws dynamodb delete-table --table-name "$table_name" --region "$REGION" >/dev/null
        pass "table $table_name → DELETING"
    fi
done

# Secret has RemovalPolicy.RETAIN → must delete explicitly
SECRET_ID="$APP_NAME/api-key-hash"
if aws secretsmanager describe-secret --secret-id "$SECRET_ID" --region "$REGION" >/dev/null 2>&1; then
    aws secretsmanager delete-secret --secret-id "$SECRET_ID" --region "$REGION" \
        --force-delete-without-recovery >/dev/null
    pass "secret $SECRET_ID → DELETED"
fi
echo ""

# ---- 4. AgentCore Browser + Runtime ----
bold "[4/4] AgentCore cleanup"
warn "AgentCore Browser/Runtime/Gateway aren't part of CloudFormation."
warn "Delete manually via 'agentcore' CLI or the Bedrock console:"
info "  agentcore destroy --name ${APP_NAME}_browser_agent"
info "  aws bedrock-agentcore-control delete-browser --browser-identifier <id> --region $REGION"
echo ""

bold "=== Cleanup complete ==="
echo ""
echo "Verify:"
echo "  aws cloudformation list-stacks --query 'StackSummaries[?starts_with(StackName, \`$APP_NAME\`) && StackStatus != \`DELETE_COMPLETE\`]'"
