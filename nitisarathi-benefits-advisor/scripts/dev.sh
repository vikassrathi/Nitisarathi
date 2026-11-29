#!/bin/bash
# NitiSarathi Local Development Script

set -e

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo "=========================================="
echo "NitiSarathi Local Development"
echo "=========================================="

# Start backend
start_backend() {
    echo -e "${YELLOW}Starting FastAPI backend...${NC}"
    cd "$(dirname "$0")/.."
    uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000 &
    BACKEND_PID=$!
    echo -e "${GREEN}Backend started at http://localhost:8000${NC}"
    echo -e "${GREEN}API docs at http://localhost:8000/api/docs${NC}"
}

# Start frontend
start_frontend() {
    echo -e "${YELLOW}Starting React frontend...${NC}"
    cd "$(dirname "$0")/../frontend-react"
    npm run dev &
    FRONTEND_PID=$!
    echo -e "${GREEN}Frontend started at http://localhost:3000${NC}"
}

# Cleanup on exit
cleanup() {
    echo ""
    echo -e "${YELLOW}Shutting down...${NC}"
    kill $BACKEND_PID 2>/dev/null || true
    kill $FRONTEND_PID 2>/dev/null || true
    echo -e "${GREEN}Done.${NC}"
}

trap cleanup EXIT

# Main
main() {
    case "${1:-all}" in
        backend)
            start_backend
            wait $BACKEND_PID
            ;;
        frontend)
            start_frontend
            wait $FRONTEND_PID
            ;;
        all)
            start_backend
            sleep 2
            start_frontend
            echo ""
            echo "=========================================="
            echo -e "${GREEN}Development servers running${NC}"
            echo "Backend: http://localhost:8000"
            echo "Frontend: http://localhost:3000"
            echo "API Docs: http://localhost:8000/api/docs"
            echo "=========================================="
            echo "Press Ctrl+C to stop"
            wait
            ;;
        *)
            echo "Usage: $0 [backend|frontend|all]"
            exit 1
            ;;
    esac
}

main "$@"
