# NitiSarathi for Azure Container Apps: one container serving the React app and the API.
# Build from the repo root:  az acr build -f deploy/azure/Dockerfile .
# Speech uses Azure AI Speech, so the local speech model is not installed (smaller image).

FROM node:22-alpine AS web
WORKDIR /web
COPY nitisarathi-benefits-advisor/frontend-react/package.json nitisarathi-benefits-advisor/frontend-react/package-lock.json ./
RUN npm ci
COPY nitisarathi-benefits-advisor/frontend-react/ ./
RUN npm run build

FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
# ffmpeg converts browser voice notes (WebM) for Azure Speech
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY nitisarathi-benefits-advisor/requirements-lambda.txt .
RUN pip install -r requirements-lambda.txt "uvicorn[standard]>=0.27.0" "moto[dynamodb,s3]>=5.0.0"
COPY nitisarathi-benefits-advisor/agents ./agents
COPY nitisarathi-benefits-advisor/backend ./backend
COPY nitisarathi-benefits-advisor/config ./config
COPY nitisarathi-benefits-advisor/data ./data
COPY nitisarathi-benefits-advisor/utils ./utils
COPY --from=web /web/dist ./static
ENV STATIC_DIR=/app/static
EXPOSE 8000
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
