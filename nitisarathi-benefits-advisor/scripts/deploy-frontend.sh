#!/bin/bash
# NitiSarathi Frontend Deployment
# Deploys: Build React app → Sync to S3 → Invalidate CloudFront

set -e

STAGE="${1:-${STAGE:-dev}}"
STACK_NAME="nitisarathi-${STAGE}"
REGION="${AWS_REGION:-us-east-1}"

echo "=========================================="
echo "NitiSarathi Frontend Deployment"
echo "=========================================="
echo "Stack: $STACK_NAME | Region: $REGION | Stage: $STAGE"
echo ""

# Change to project directory
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

# Get outputs from CloudFormation
FRONTEND_BUCKET=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --query "Stacks[0].Outputs[?OutputKey=='FrontendBucket'].OutputValue" \
    --output text --region "$REGION" 2>/dev/null || echo "")

CLOUDFRONT_ID=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --query "Stacks[0].Outputs[?OutputKey=='CloudFrontDistributionId'].OutputValue" \
    --output text --region "$REGION" 2>/dev/null || echo "")

API_URL=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" \
    --output text --region "$REGION" 2>/dev/null || echo "")

if [ -z "$FRONTEND_BUCKET" ] || [ "$FRONTEND_BUCKET" = "None" ]; then
    echo "Error: Frontend bucket not found. Deploy backend first."
    exit 1
fi

echo "Building frontend..."
cd frontend-react
echo "VITE_API_URL=/api" > .env.production
npm install
npm run build

echo "Uploading to S3..."
aws s3 sync dist/ "s3://$FRONTEND_BUCKET/" --delete --region "$REGION"

echo "Invalidating CloudFront cache..."
if [ -n "$CLOUDFRONT_ID" ] && [ "$CLOUDFRONT_ID" != "None" ]; then
    aws cloudfront create-invalidation \
        --distribution-id "$CLOUDFRONT_ID" \
        --paths "/*" > /dev/null
    echo "CloudFront cache invalidated."
fi

# Get CloudFront URL
CLOUDFRONT_URL=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --query "Stacks[0].Outputs[?OutputKey=='CloudFrontUrl'].OutputValue" \
    --output text --region "$REGION" 2>/dev/null || echo "Not available")

echo ""
echo "=========================================="
echo "Frontend deployed successfully!"
echo "=========================================="
echo "S3 Bucket: s3://$FRONTEND_BUCKET/"
echo "CloudFront: $CLOUDFRONT_URL"
echo ""
