#!/usr/bin/env bash
# Creates an ffmpeg Lambda layer for ARM64.
# Uses a static ffmpeg build from https://johnvansickle.com/ffmpeg/
# or the AWS-provided community layer.
#
# Usage: ./scripts/setup-ffmpeg-layer.sh [region]

set -euo pipefail

REGION="${1:-us-east-1}"
LAYER_NAME="ffmpeg-arm64"
ARCH="arm64"

# Pinned SHA-256 of the upstream tarball. The static build site does not
# publish per-file checksums, so we compute and pin a known-good hash.
# When upgrading to a new ffmpeg version, recompute via:
#   curl -sL "https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-arm64-static.tar.xz" \
#     | shasum -a 256
# and update the value below.
EXPECTED_SHA256="f4149bb2b0784e30e99bdda85471c9b5930d3402014e934a5098b41d0f7201b1"

echo "=== Setting up ffmpeg Lambda layer (${ARCH}) in ${REGION} ==="

# Check if layer already exists
EXISTING=$(aws lambda list-layer-versions \
  --layer-name "${LAYER_NAME}" \
  --region "${REGION}" \
  --query 'LayerVersions[0].LayerVersionArn' \
  --output text 2>/dev/null || echo "None")

if [ "${EXISTING}" != "None" ] && [ "${EXISTING}" != "" ]; then
  echo "Layer already exists: ${EXISTING}"
  echo "To use in CDK, set the ARN in compute-stack.ts"
  exit 0
fi

WORK_DIR=$(mktemp -d)
trap 'rm -rf "${WORK_DIR}"' EXIT

echo "Downloading static ffmpeg build for aarch64..."
curl -sL "https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-arm64-static.tar.xz" \
  -o "${WORK_DIR}/ffmpeg.tar.xz"

# Verify the download against a pinned SHA-256 before extracting. Static
# binaries from third-party hosts are a supply-chain risk: a compromised
# or man-in-the-middle download would inject a malicious binary into the
# Lambda layer, where it would run with the Lambda's IAM permissions on
# every invocation. Failing here is much safer than failing later.
echo "Verifying SHA-256 checksum..."
if command -v sha256sum >/dev/null 2>&1; then
  ACTUAL_SHA256=$(sha256sum "${WORK_DIR}/ffmpeg.tar.xz" | cut -d' ' -f1)
elif command -v shasum >/dev/null 2>&1; then
  ACTUAL_SHA256=$(shasum -a 256 "${WORK_DIR}/ffmpeg.tar.xz" | cut -d' ' -f1)
else
  echo "ERROR: neither sha256sum nor shasum is available; cannot verify download" >&2
  exit 1
fi

if [ "${ACTUAL_SHA256}" != "${EXPECTED_SHA256}" ]; then
  echo "ERROR: ffmpeg checksum mismatch" >&2
  echo "  expected: ${EXPECTED_SHA256}" >&2
  echo "  actual:   ${ACTUAL_SHA256}" >&2
  echo "If the upstream tarball was legitimately updated, recompute the hash" >&2
  echo "and update EXPECTED_SHA256 at the top of this script." >&2
  exit 1
fi
echo "Checksum OK."

echo "Extracting..."
mkdir -p "${WORK_DIR}/layer/bin"
tar -xf "${WORK_DIR}/ffmpeg.tar.xz" -C "${WORK_DIR}" --strip-components=1
cp "${WORK_DIR}/ffmpeg" "${WORK_DIR}/layer/bin/ffmpeg"
chmod +x "${WORK_DIR}/layer/bin/ffmpeg"

echo "Creating layer zip..."
(cd "${WORK_DIR}/layer" && zip -r9 "${WORK_DIR}/ffmpeg-layer.zip" .)

echo "Publishing Lambda layer..."
LAYER_ARN=$(aws lambda publish-layer-version \
  --layer-name "${LAYER_NAME}" \
  --description "Static ffmpeg binary for ARM64 Lambda" \
  --zip-file "fileb://${WORK_DIR}/ffmpeg-layer.zip" \
  --compatible-runtimes python3.12 \
  --compatible-architectures arm64 \
  --region "${REGION}" \
  --query 'LayerVersionArn' \
  --output text)

echo ""
echo "=== Layer published ==="
echo "ARN: ${LAYER_ARN}"
echo ""
echo "Update compute-stack.ts with this ARN if needed."
