#!/usr/bin/env bash
# NitiSarathi on Azure Container Apps (one container: React app + API).
#
#   ./deploy/azure/deploy.sh update          # build the image in Azure (ACR) and roll out a new revision
#   ./deploy/azure/deploy.sh set-keys        # push Azure AI / Speech keys from .env into Container App secrets
#   ./deploy/azure/deploy.sh set-whatsapp    # push WHATSAPP_* from .env (after Meta setup)
#   ./deploy/azure/deploy.sh idle            # scale to zero when unused (~free; first request cold-starts, sessions reset)
#   ./deploy/azure/deploy.sh always-on       # keep 1 replica running (demo days)
#   ./deploy/azure/deploy.sh status          # URL, replicas, health
#   ./deploy/azure/deploy.sh destroy         # delete the whole resource group (stops all billing)
#
# Resources (created once, see docs/deployment.md): resource group nitisarathi-rg,
# Container Apps env nitisarathi-env + app nitisarathi (Central India), container registry,
# Azure AI Foundry resource (South India: chat + transcription model deployments),
# Azure AI Speech F0 (Central India).
# Secrets are read from the git-ignored .env and stored as Container App secrets.
set -euo pipefail

RG="${RG:-nitisarathi-rg}"
APP="${APP:-nitisarathi}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

acr() { az acr list -g "$RG" --query "[0].name" -o tsv; }
url() { echo "https://$(az containerapp show -g "$RG" -n "$APP" --query properties.configuration.ingress.fqdn -o tsv)"; }
load_env() { [ -f .env ] || { echo "Missing .env"; exit 1; }; set -a; . ./.env; set +a; }

case "${1:-}" in
  update)
    tag="v$(date +%Y%m%d%H%M)"
    az acr build -r "$(acr)" -t "nitisarathi:$tag" -f deploy/azure/Dockerfile . --no-logs -o none
    az containerapp update -g "$RG" -n "$APP" --image "$(acr).azurecr.io/nitisarathi:$tag" -o none
    echo "Deployed $tag: $(url)"
    ;;
  set-keys)
    load_env
    az containerapp secret set -g "$RG" -n "$APP" -o none --secrets \
      "azure-ai-key=$AZURE_AI_KEY" "azure-speech-key=$AZURE_SPEECH_KEY"
    az containerapp update -g "$RG" -n "$APP" -o none --set-env-vars \
      "AZURE_AI_ENDPOINT=$AZURE_AI_ENDPOINT" AZURE_AI_KEY=secretref:azure-ai-key \
      "AZURE_AI_CHAT_DEPLOYMENT=$AZURE_AI_CHAT_DEPLOYMENT" \
      "AZURE_AI_TRANSCRIBE_DEPLOYMENT=$AZURE_AI_TRANSCRIBE_DEPLOYMENT" \
      "AZURE_AI_API_VERSION=$AZURE_AI_API_VERSION" \
      AZURE_SPEECH_KEY=secretref:azure-speech-key "AZURE_SPEECH_REGION=$AZURE_SPEECH_REGION"
    echo "Azure AI keys updated"
    ;;
  set-whatsapp)
    load_env
    az containerapp secret set -g "$RG" -n "$APP" -o none --secrets \
      "wa-token=$WHATSAPP_ACCESS_TOKEN" "wa-app-secret=$WHATSAPP_APP_SECRET" "wa-verify-token=$WHATSAPP_VERIFY_TOKEN"
    az containerapp update -g "$RG" -n "$APP" -o none --set-env-vars \
      WHATSAPP_ACCESS_TOKEN=secretref:wa-token WHATSAPP_APP_SECRET=secretref:wa-app-secret \
      WHATSAPP_VERIFY_TOKEN=secretref:wa-verify-token "WHATSAPP_PHONE_NUMBER_ID=$WHATSAPP_PHONE_NUMBER_ID" \
      "WHATSAPP_DISPLAY_NUMBER=${WHATSAPP_DISPLAY_NUMBER:-}" "WHATSAPP_API_VERSION=${WHATSAPP_API_VERSION:-v23.0}"
    echo "WhatsApp configured. Webhook URL for Meta: $(url)/api/whatsapp/webhook"
    ;;
  set-twilio)
    load_env
    az containerapp secret set -g "$RG" -n "$APP" -o none --secrets \
      "tw-sid=$TWILIO_ACCOUNT_SID" "tw-token=$TWILIO_AUTH_TOKEN"
    az containerapp update -g "$RG" -n "$APP" -o none --set-env-vars \
      TWILIO_ACCOUNT_SID=secretref:tw-sid TWILIO_AUTH_TOKEN=secretref:tw-token \
      "TWILIO_WHATSAPP_NUMBER=${TWILIO_WHATSAPP_NUMBER:-whatsapp:+14155238886}" \
      "TWILIO_SANDBOX_JOIN=${TWILIO_SANDBOX_JOIN:-}"
    echo "Twilio WhatsApp configured. Webhook URL: $(url)/api/whatsapp/twilio"
    ;;
  set-telegram)
    load_env
    az containerapp secret set -g "$RG" -n "$APP" -o none --secrets \
      "tg-bot-token=$TELEGRAM_BOT_TOKEN" "tg-webhook-secret=$TELEGRAM_WEBHOOK_SECRET"
    az containerapp update -g "$RG" -n "$APP" -o none --set-env-vars \
      TELEGRAM_BOT_TOKEN=secretref:tg-bot-token TELEGRAM_WEBHOOK_SECRET=secretref:tg-webhook-secret \
      "TELEGRAM_BOT_USERNAME=${TELEGRAM_BOT_USERNAME:-}"
    echo "Telegram configured. Webhook URL: $(url)/api/telegram/webhook"
    ;;
  idle) az containerapp update -g "$RG" -n "$APP" --min-replicas 0 -o none && echo "Scales to zero when idle" ;;
  always-on) az containerapp update -g "$RG" -n "$APP" --min-replicas 1 -o none && echo "1 replica always on" ;;
  status)
    az containerapp show -g "$RG" -n "$APP" --query "{state:properties.runningStatus, minReplicas:properties.template.scale.minReplicas, image:properties.template.containers[0].image}" -o table
    echo "URL: $(url)"; curl -s -m 15 "$(url)/api/health"; echo
    ;;
  destroy) az group delete -n "$RG" --yes && echo "Deleted $RG" ;;
  *) sed -n '2,12p' "$0"; exit 1 ;;
esac
