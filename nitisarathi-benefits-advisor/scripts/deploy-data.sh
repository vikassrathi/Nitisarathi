#!/bin/bash
# NitiSarathi Data Deployment Script
# Deploys: S3 scheme data + DynamoDB sync

set -e

STAGE="${1:-${STAGE:-dev}}"
STACK_NAME="nitisarathi-${STAGE}"
REGION=${AWS_REGION:-us-east-1}

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo "=========================================="
echo -e "${BLUE}NitiSarathi Data Deployment${NC}"
echo "=========================================="

# Change to project directory
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

DATA_BUCKET=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --query "Stacks[0].Outputs[?OutputKey=='DataBucket'].OutputValue" \
    --output text --region "$REGION" 2>/dev/null || echo "")

if [ -z "$DATA_BUCKET" ] || [ "$DATA_BUCKET" = "None" ]; then
    echo -e "${YELLOW}Data bucket not found for stack $STACK_NAME. Deploy backend first.${NC}"
    exit 1
fi

# Upload schemes to S3
echo -e "${YELLOW}Uploading scheme data to S3...${NC}"
aws s3 sync data/schemes/ "s3://$DATA_BUCKET/schemes/" --region $REGION
echo -e "${GREEN}Schemes uploaded: $(ls data/schemes/*.json 2>/dev/null | wc -l) files${NC}"

# Upload stacking map
echo -e "${YELLOW}Uploading stacking map...${NC}"
aws s3 cp data/stacking_map.json "s3://$DATA_BUCKET/stacking/stacking_map.json" --region $REGION 2>/dev/null || echo "stacking_map.json not found"

# Upload document registry
echo -e "${YELLOW}Uploading document registry...${NC}"
aws s3 cp data/document_registry.json "s3://$DATA_BUCKET/documents/document_registry.json" --region $REGION 2>/dev/null || echo "document_registry.json not found"

# Sync to DynamoDB
echo -e "${YELLOW}Syncing schemes to DynamoDB...${NC}"
python -c "
import sys
sys.path.insert(0, '.')
from utils.scheme_db import sync_local_to_dynamodb
result = sync_local_to_dynamodb()
print(f'Synced {len(result) if result else 0} schemes to DynamoDB')
" 2>/dev/null || echo "DynamoDB sync requires project Python environment"

echo ""
echo "=========================================="
echo -e "${GREEN}Data Deployment Complete!${NC}"
echo "=========================================="
echo "S3 Bucket: s3://$DATA_BUCKET/"
echo ""
echo "Verify:"
echo "  aws s3 ls s3://$DATA_BUCKET/schemes/ | wc -l"
echo "  aws dynamodb scan --table-name nitisarathi-schemes --select COUNT"
