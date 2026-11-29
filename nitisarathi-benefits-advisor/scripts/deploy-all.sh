#!/bin/bash
# NitiSarathi Full Deployment
# Deploys backend and frontend together

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
STAGE="${1:-${STAGE:-dev}}"

echo "=========================================="
echo "NitiSarathi Full Deployment"
echo "=========================================="
echo "Stage: $STAGE"
echo ""

"$SCRIPT_DIR/deploy-backend.sh" "$STAGE"
"$SCRIPT_DIR/deploy-frontend.sh" "$STAGE"

echo "=========================================="
echo "Full deployment complete!"
echo "=========================================="
