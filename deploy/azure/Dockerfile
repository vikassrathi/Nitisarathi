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
# ffmpeg converts browser voice notes (WebM) for Azure Speech; tesseract-ocr enables Hindi/Devanagari & English scanned form OCR
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    tesseract-ocr \
    tesseract-ocr-hin \
    tesseract-ocr-mar \
    tesseract-ocr-guj \
    tesseract-ocr-kan \
    tesseract-ocr-tam \
    tesseract-ocr-ben \
    tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY nitisarathi-benefits-advisor/requirements.txt .
RUN pip install -r requirements.txt
COPY nitisarathi-benefits-advisor/agents ./agents
COPY nitisarathi-benefits-advisor/backend ./backend
COPY nitisarathi-benefits-advisor/data ./data
COPY nitisarathi-benefits-advisor/utils ./utils
COPY form-filler-service ./form-filler-service
COPY --from=web /web/dist ./static
ENV STATIC_DIR=/app/static
ENV FORM_FILLER_SERVICE_URL=http://127.0.0.1:8001
EXPOSE 8000
CMD ["sh", "-c", "uvicorn --app-dir /app/form-filler-service app:app --host 127.0.0.1 --port 8001 & exec uvicorn backend.main:app --host 0.0.0.0 --port 8000"]
