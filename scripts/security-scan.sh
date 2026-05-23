#!/bin/bash
# Security scanning script for Autonomous Video Demo Generator
# Runs bandit (Python), npm audit (JS/TS), and basic secrets detection

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV_BIN="$PROJECT_ROOT/.venv/bin"
EXIT_CODE=0

echo "============================================"
echo "  Security Scan - $(date '+%Y-%m-%d %H:%M:%S')"
echo "============================================"
echo ""

# --- 1. Bandit (Python security linter) ---
echo "--- [1/4] Bandit: Python Security Analysis ---"
if [ -x "$VENV_BIN/bandit" ]; then
    PYTHON_DIRS=""
    for pkg in api analyzer script_generator browser_automation narration; do
        PKG_DIR="$PROJECT_ROOT/packages/$pkg/src"
        if [ -d "$PKG_DIR" ]; then
            PYTHON_DIRS="$PYTHON_DIRS $PKG_DIR"
        fi
    done

    if [ -n "$PYTHON_DIRS" ]; then
        $VENV_BIN/bandit -r $PYTHON_DIRS \
            -f txt \
            --severity-level medium \
            -x "**/test_*,**/tests/**,**/__pycache__/**" \
            2>&1 || EXIT_CODE=1
    else
        echo "  No Python source directories found, skipping."
    fi
else
    echo "  bandit not found in venv. Install with: .venv/bin/pip install bandit"
fi
echo ""

# --- 2. npm audit (JS/TS dependency vulnerabilities) ---
echo "--- [2/4] npm audit: Dependency Vulnerabilities ---"

# Frontend (production deps only — dev-only vulns in vite/vitest/esbuild are
# tracked separately in build-and-test/security-test-instructions.md)
if [ -f "$PROJECT_ROOT/packages/frontend/package.json" ]; then
    echo "  Scanning packages/frontend (production deps)..."
    (cd "$PROJECT_ROOT/packages/frontend" && npm audit --omit=dev 2>&1) || EXIT_CODE=1
else
    echo "  No frontend package.json found, skipping."
fi

# Infrastructure
# brace-expansion 5.0.5 inside aws-cdk-lib is documented as accepted residual
# risk; treat it as a warning rather than a hard failure.
if [ -f "$PROJECT_ROOT/infra/package.json" ]; then
    echo "  Scanning infra..."
    INFRA_AUDIT=$(cd "$PROJECT_ROOT/infra" && npm audit 2>&1 || true)
    echo "$INFRA_AUDIT"
    # Fail only on findings outside the documented residual list.
    UNEXPECTED=$(echo "$INFRA_AUDIT" | grep -E "^(high|critical)" | grep -v "brace-expansion" || true)
    if [ -n "$UNEXPECTED" ]; then
        EXIT_CODE=1
    fi
else
    echo "  No infra package.json found, skipping."
fi
echo ""

# --- 3. pip-audit (Python dependency vulnerabilities) ---
echo "--- [3/4] pip-audit: Python Dependency Vulnerabilities ---"
if [ -x "$VENV_BIN/pip-audit" ]; then
    for pkg in api analyzer script_generator browser_automation narration; do
        REQ_FILE="$PROJECT_ROOT/packages/$pkg/requirements.txt"
        if [ -f "$REQ_FILE" ]; then
            echo "  Scanning packages/$pkg/requirements.txt..."
            $VENV_BIN/pip-audit -r "$REQ_FILE" --desc 2>&1 || EXIT_CODE=1
        fi
    done
else
    echo "  pip-audit not found in venv. Install with: .venv/bin/pip install pip-audit"
fi
echo ""

# --- 4. Secrets detection (basic grep-based) ---
echo "--- [4/4] Secrets Detection ---"
echo "  Scanning for hardcoded secrets, API keys, and credentials..."

SECRETS_FOUND=0
# Common secret patterns
PATTERNS=(
    'AKIA[0-9A-Z]{16}'                          # AWS Access Key ID
    '["\x27]sk-[a-zA-Z0-9]{20,}'                # OpenAI/Anthropic API keys
    'password\s*=\s*["\x27][^"\x27]{4,}'        # Hardcoded passwords
    'secret_key\s*=\s*["\x27][^"\x27]{4,}'      # Secret keys
    'api_key\s*=\s*["\x27][^"\x27]{4,}'         # API keys
    'BEGIN (RSA |DSA |EC )?PRIVATE KEY'          # Private keys
    'ghp_[a-zA-Z0-9]{36}'                       # GitHub personal access tokens
)

for pattern in "${PATTERNS[@]}"; do
    MATCHES=$(grep -rn --include="*.py" --include="*.ts" --include="*.tsx" --include="*.js" --include="*.json" \
        --exclude-dir=node_modules --exclude-dir=.venv --exclude-dir=__pycache__ \
        --exclude-dir=cdk.out --exclude-dir=cdk.out.deploy --exclude-dir=build \
        -E "$pattern" "$PROJECT_ROOT/packages" "$PROJECT_ROOT/infra" 2>/dev/null \
        | grep -v "test_" || true)
    if [ -n "$MATCHES" ]; then
        echo "  ⚠️  Potential secret found:"
        echo "$MATCHES"
        SECRETS_FOUND=1
        EXIT_CODE=1
    fi
done

if [ "$SECRETS_FOUND" -eq 0 ]; then
    echo "  ✅ No hardcoded secrets detected."
fi
echo ""

# --- Summary ---
echo "============================================"
if [ "$EXIT_CODE" -eq 0 ]; then
    echo "  ✅ All security checks passed"
else
    echo "  ⚠️  Security issues found — review above"
fi
echo "============================================"

exit $EXIT_CODE
