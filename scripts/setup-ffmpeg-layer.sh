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
