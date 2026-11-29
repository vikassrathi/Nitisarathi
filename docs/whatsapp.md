# WhatsApp Channel

Families talk to NitiSarathi on WhatsApp by **text, voice notes or tap-to-answer buttons**, and get their schemes in the same chat. The WhatsApp bot uses the same pipeline as the web chat.

```
WhatsApp user ──► Meta Cloud API ──► POST /api/whatsapp/webhook (signature-checked, 200 returned at once)
                                          │ background thread
                                          ▼
                     voice note? ─► download media ─► local speech model (local, keyless) ─► text
                                          ▼
                         WhatsAppBot.handle_message()  (backend/whatsapp_bot.py)
                                          ▼
                     Supervisor.orchestrate()  ← the same pipeline as the web chat
                                          ▼
              text / reply buttons / list messages ─► Meta Cloud API ─► user
```

## Files

| File | Role |
|------|------|
| `backend/routers/whatsapp.py` | Webhook verify (GET), incoming messages (POST), `/simulate`, `/status` |
| `backend/whatsapp_bot.py` | Conversation logic: welcome + language buttons, restart, voice-note echo ("🎤 I heard: …"), tap-to-answer options per question, WhatsApp-formatted results |
| `utils/whatsapp_client.py` | Graph API calls: send text/buttons/list, mark as read, download media, HMAC signature check |
| `utils/speech_to_text.py` | Speech-to-text chain: **Azure AI Speech** → an Azure AI transcription model → a local speech model (keyless) |
| `utils/azure_ai.py` | Azure clients: chat (AI chat model), transcription, Speech STT, neural TTS (OGG/Opus voice notes) |
| `frontend-react/src/components/WhatsApp/WhatsAppModal.jsx` | "How it works on WhatsApp", the real-number link (when configured), and Share |

## Behaviour

- **Session per phone number:** `wa-<sha256(phone)>`, so the number itself is never stored as the session key.
- **First message / "hi" / "restart"** shows a welcome and language buttons (हिंदी · मराठी · English).
- **Questions with fixed answers** get buttons or lists: no more members, no land, ration card, house type, caste, bank account, special situations. Anything can also be typed or spoken.
- **Voice notes** are transcribed (Azure AI Speech when configured, else local speech model), and the bot echoes what it heard so the user can correct it. **Voice in → voice out:** when the user sent a voice note, the reply is also sent as a neural-voice note (Azure Speech).
- **Website vs WhatsApp:** since the voice-first redesign (2026-11-29) the website no longer embeds this chat. It uses the voice assistant (`/api/assistant/turn`, see [frontend.md](frontend.md)). Both share the same supervisor, intake (with the understanding model and follow-ups), eligibility and Hindi texts; the bot reuses the same answer options (`OPTIONS`, now with Hindi labels such as बीपीएल (गरीबी रेखा से नीचे), अन्य पिछड़ा वर्ग). Hindi/Marathi transcripts without the AI key go through the Devanagari keyword and number mapping in the intake (`_romanize_keywords`, fuzzy state names, spoken numbers such as "पैंतालीस" → 45).
- **Results** come as two messages: schemes with amounts (cash, cover and loans separate), then documents, "you could also qualify for", where to apply, and a Restart button.
- **Follow-ups** after the results ("कौन सी योजना", "more") are answered by the supervisor's follow-up handler.
- **Meta retries** are de-duplicated by message id. Delivery/read status callbacks are ignored.

### Voice note speed (measured on a 10-core laptop, CPU, int8)

| `LOCAL_STT_MODEL` | First load | Per short voice note | Hindi accuracy |
|---|---|---|---|
| `small` (default) | ~2 min download, once | **2–4 s** | OK; misspells some place names (fuzzy matching recovers states) |
| `medium` | ~6 min download, once | 20–38 s | Clearly better |

On the 2-vCPU Azure VM expect roughly 2× these times.

## Without keys (judges, local dev)

- `POST /api/whatsapp/simulate` runs the bot without WhatsApp (used for testing). On the website, the **Use on WhatsApp** item explains the real-number flow and shows **"WhatsApp key not set"** until Meta keys are configured.
- `POST /api/whatsapp/webhook` still accepts Meta payloads, and replies are logged as `WhatsApp key not set: not sending …`.

## Setting up Meta WhatsApp Cloud API

1. **Create an app:** https://developers.facebook.com → My Apps → Create App → use case *"Connect with customers through WhatsApp"* (Business type). Link or create a Meta Business portfolio.
2. **API Setup** (WhatsApp → API Setup):
   - Note the **Phone number ID** → `WHATSAPP_PHONE_NUMBER_ID`, and the test number → `WHATSAPP_DISPLAY_NUMBER`.
   - Add up to **5 recipient phone numbers** and verify each with the code Meta sends. **Only these numbers can chat with a test number**, which is why judges use the in-app simulator.
3. **Permanent token:** Business Settings → Users → System users → add an admin system user → Assign assets (your app) → Generate token with `whatsapp_business_messaging` and `whatsapp_business_management` → `WHATSAPP_ACCESS_TOKEN`. The temporary token on the API Setup page expires in 24 h.
4. **App secret:** App settings → Basic → App secret → `WHATSAPP_APP_SECRET` (turns on signature verification).
5. **Webhook:** WhatsApp → Configuration → Callback URL `https://<your-domain>/api/whatsapp/webhook`, Verify token = any random string you also set as `WHATSAPP_VERIFY_TOKEN` → **Verify and save** → under Webhook fields, **Subscribe to `messages`**.
6. From a registered phone, send **"hi"** to the test number.

Meta needs a public **HTTPS** URL: use the live Container App, `https://<app>.azurecontainerapps.io/api/whatsapp/webhook`. Put the WhatsApp values in the git-ignored `.env` and run `./deploy/azure/deploy.sh set-whatsapp`. Secrets never go in git.

**Why only 5 numbers on a test number, and how to remove the limit:** Meta's test numbers are a sandbox, and each recipient must confirm a code on their own phone (there's no API to add people). To let anyone, judges included, message the bot, register a real business number. A virtual number (about US$1–2/month) that can receive a verification voice call works, with no SIM needed. Meta also reviews the display name.

## Not built yet

- **Pre-filled application PDFs** sent in the chat.
- **"Seek guidance":** a hand-off to a human helper or government office.
- Message templates for business-initiated messages (reminders). The bot only replies inside WhatsApp's 24-hour customer-service window, which needs no templates.
