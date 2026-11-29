#!/bin/bash
# NitiSarathi Deployment Script

set -e

STAGE=${1:-dev}
REGION=${AWS_REGION:-us-east-1}

echo "=========================================="
echo "NitiSarathi Deployment - Stage: $STAGE"
echo "=========================================="

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check prerequisites
check_prerequisites() {
    echo -e "${YELLOW}Checking prerequisites...${NC}"

    if ! command -v sam &> /dev/null; then
        echo -e "${RED}AWS SAM CLI not found. Install it first.${NC}"
        exit 1
    fi

    if ! command -v aws &> /dev/null; then
        echo -e "${RED}AWS CLI not found. Install it first.${NC}"
        exit 1
    fi

    if ! command -v node &> /dev/null; then
        echo -e "${RED}Node.js not found. Install it first.${NC}"
        exit 1
    fi

    echo -e "${GREEN}All prerequisites met.${NC}"
}

# Build backend
build_backend() {
    echo -e "${YELLOW}Building backend...${NC}"

    # Install Python dependencies
    pip install -r requirements.txt -t .aws-sam/build/

    # SAM build
    sam build --use-container

    echo -e "${GREEN}Backend build complete.${NC}"
}

# Build frontend
build_frontend() {
    echo -e "${YELLOW}Building frontend...${NC}"

    cd frontend-react

    # Install dependencies
    npm install

    # Build for production
    npm run build

    cd ..

    echo -e "${GREEN}Frontend build complete.${NC}"
}

# Deploy backend (SAM)
deploy_backend() {
    echo -e "${YELLOW}Deploying backend to AWS...${NC}"

    sam deploy \
        --stack-name "nitisarathi-$STAGE" \
        --parameter-overrides "Stage=$STAGE" \
        --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND \
        --region $REGION \
        --resolve-s3 \
        --no-confirm-changeset

    # Get outputs
    API_URL=$(aws cloudformation describe-stacks \
        --stack-name "nitisarathi-$STAGE" \
        --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" \
        --output text \
        --region $REGION)

    FRONTEND_BUCKET=$(aws cloudformation describe-stacks \
        --stack-name "nitisarathi-$STAGE" \
        --query "Stacks[0].Outputs[?OutputKey=='FrontendBucket'].OutputValue" \
        --output text \
        --region $REGION)

    CLOUDFRONT_URL=$(aws cloudformation describe-stacks \
        --stack-name "nitisarathi-$STAGE" \
        --query "Stacks[0].Outputs[?OutputKey=='CloudFrontUrl'].OutputValue" \
        --output text \
        --region $REGION)

    echo -e "${GREEN}Backend deployed. API URL: $API_URL${NC}"
}

# Deploy frontend to S3
deploy_frontend() {
    echo -e "${YELLOW}Deploying frontend to S3...${NC}"

    if [ -z "$FRONTEND_BUCKET" ]; then
        echo -e "${RED}Frontend bucket not found. Deploy backend first.${NC}"
        exit 1
    fi

    # Sync build to S3
    aws s3 sync frontend-react/dist/ "s3://$FRONTEND_BUCKET/" \
        --delete \
        --region $REGION

    echo -e "${GREEN}Frontend deployed to S3.${NC}"
    echo -e "${GREEN}CloudFront URL: $CLOUDFRONT_URL${NC}"
}

# Upload scheme data
upload_data() {
    echo -e "${YELLOW}Uploading scheme data...${NC}"

    DATA_BUCKET=$(aws cloudformation describe-stacks \
        --stack-name "nitisarathi-$STAGE" \
        --query "Stacks[0].Outputs[?OutputKey=='DataBucket'].OutputValue" \
        --output text \
        --region $REGION)

    if [ -z "$DATA_BUCKET" ]; then
        echo -e "${RED}Data bucket not found.${NC}"
        exit 1
    fi

    # Upload schemes
    aws s3 sync data/schemes/ "s3://$DATA_BUCKET/schemes/" --region $REGION

    # Upload other data files
    aws s3 cp data/stacking_map.json "s3://$DATA_BUCKET/stacking_map.json" --region $REGION 2>/dev/null || true
    aws s3 cp data/document_registry.json "s3://$DATA_BUCKET/document_registry.json" --region $REGION 2>/dev/null || true

    echo -e "${GREEN}Data uploaded.${NC}"
}

# Main deployment flow
main() {
    check_prerequisites

    echo ""
    echo "Select deployment option:"
    echo "1) Full deployment (backend + frontend + data)"
    echo "2) Backend only"
    echo "3) Frontend only"
    echo "4) Data only"
    read -p "Enter option (1-4): " option

    case $option in
        1)
            build_backend
            build_frontend
            deploy_backend
            upload_data
            deploy_frontend
            ;;
        2)
            build_backend
            deploy_backend
            ;;
        3)
            build_frontend
            deploy_frontend
            ;;
        4)
            upload_data
            ;;
        *)
            echo -e "${RED}Invalid option${NC}"
            exit 1
            ;;
    esac

    echo ""
    echo "=========================================="
    echo -e "${GREEN}Deployment complete!${NC}"
    echo "=========================================="
    echo "API URL: $API_URL"
    echo "CloudFront URL: $CLOUDFRONT_URL"
}

main
