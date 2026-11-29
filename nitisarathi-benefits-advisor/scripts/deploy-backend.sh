#!/bin/bash
# NitiSarathi Backend Deployment
# Deploys: SAM build → SAM deploy → Upload data to S3

set -e

STAGE="${1:-${STAGE:-dev}}"
STACK_NAME="nitisarathi-${STAGE}"
REGION="${AWS_REGION:-us-east-1}"

echo "=========================================="
echo "NitiSarathi Backend Deployment"
echo "=========================================="
echo "Stack: $STACK_NAME | Region: $REGION | Stage: $STAGE"
echo ""

# Change to project directory
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

echo "Building backend..."
sam build

echo "Pruning non-runtime files from Lambda artifact..."
BUILD_DIR=".aws-sam/build/ApiFunction"
if [ -d "$BUILD_DIR" ]; then
    rm -rf \
      "$BUILD_DIR/frontend-react" \
      "$BUILD_DIR/notebooks" \
      "$BUILD_DIR/tests" \
      "$BUILD_DIR/Docs" \
      "$BUILD_DIR/scripts" \
      "$BUILD_DIR/.git"
    find "$BUILD_DIR" -maxdepth 1 -type f \( -name "*.md" -o -name "*.pdf" -o -name "*.png" -o -name "*.jpg" \) -delete
fi

echo "Deploying to AWS..."
PARAM_OVERRIDES=("Stage=$STAGE")

if [ -n "${AWS_BEARER_TOKEN_BEDROCK:-}" ]; then
    PARAM_OVERRIDES+=("BedrockBearerToken=$AWS_BEARER_TOKEN_BEDROCK")
fi

sam deploy \
    --stack-name "$STACK_NAME" \
    --region "$REGION" \
    --parameter-overrides "${PARAM_OVERRIDES[@]}" \
    --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND \
    --resolve-s3 \
    --no-confirm-changeset

echo "Uploading scheme data..."
DATA_BUCKET=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --query "Stacks[0].Outputs[?OutputKey=='DataBucket'].OutputValue" \
    --output text --region "$REGION" 2>/dev/null || echo "")

if [ -n "$DATA_BUCKET" ] && [ "$DATA_BUCKET" != "None" ]; then
    aws s3 sync data/ "s3://$DATA_BUCKET/" --region "$REGION"
    echo "Data uploaded to s3://$DATA_BUCKET/"
fi

# Get API URL
API_URL=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" \
    --output text --region "$REGION" 2>/dev/null || echo "Not available")

echo ""
echo "=========================================="
echo "Backend deployed successfully!"
echo "=========================================="
echo "API URL: $API_URL"
echo ""
