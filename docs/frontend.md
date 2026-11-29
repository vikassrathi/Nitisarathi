# Frontend (`frontend-react/`)

A React 18 single-page app built with Vite 5 and styled with Tailwind. Icons come from `lucide-react`, HTTP goes through `axios`, routing uses `react-router-dom`, speech uses the Azure Speech SDK (or the browser's own recognition), and PDFs are made with `html2pdf.js`.

## Structure

```
src/
├── index.jsx                    # mounts <App/> in BrowserRouter
├── App.jsx                      # layout, language (top bar, remembered in localStorage), health status, routes
├── services/
│   ├── api.js                   # axios client: assistantTurn, getPipelineResults, schemes, getNews, health
│   ├── voice.js                 # listenOnce / speak: Azure Speech (token) → browser recognition → recorder
│   └── speechService.js         # browser read-aloud for the report summary
├── data/sampleFamilies.js       # scripted demo families (spoken lines in en / hi)
├── utils/
│   ├── i18n.js                  # Hindi/English labels: schemeTitle, categories, ration, caste, places, localized()
│   ├── format.js                # rupee formatting, English labels
│   └── recentChecks.js          # recent checks + last family profile, stored only in this browser
├── pages/
│   ├── ChatPage.jsx             # home: tabs Speak / Application forms / Report
│   ├── BrowseSchemesPage.jsx    # scheme catalogue → details → "Check my eligibility"
│   ├── NewsPage.jsx             # scheme news (PIB + news search)
│   ├── SavedPage.jsx, ProfilePage.jsx
└── components/
    ├── Voice/VoiceAssistant.jsx # hands-free loop: speak question → listen → /assistant/turn → repeat
    ├── Voice/LiveForm.jsx       # the form filling in as the user speaks (changed fields flash green)
    ├── Forms/formTemplates.js   # builds one bilingual form per eligible scheme + a family sheet
    ├── Forms/ApplicationForms.jsx # form list, government-style printable paper, PDF download (one / all)
    ├── Results/ResultsDashboard.jsx # report: cash vs cover, schemes with "why you qualify", documents, steps, family
    ├── Schemes/                 # SchemeList, SchemeCard, SchemeDetails (conditions from the API, in hi/en)
    ├── Layout/                  # Navbar (nav items, language switch), Sidebar (New check, recent checks)
    ├── WhatsApp/WhatsAppModal.jsx, Auth/LoginModal.jsx (demo), Common/
```

## Routes

| Path | Page |
|------|------|
| `/` | `ChatPage`. `/?session_id=…` opens a recent check on its forms. Navigation state `{checkScheme, schemeName}` starts a check focused on one scheme |
| `/browse` | `BrowseSchemesPage` |
| `/news` | `NewsPage` |
| `/saved`, `/profile` | `SavedPage`, `ProfilePage` |

## Voice flow

1. The language is chosen once, in the top bar (हिन्दी / English; other languages show "coming soon").
2. Tapping the mic calls `POST /api/assistant/turn` with `start: true`. The reply is spoken (Azure neural voice, or browser `speechSynthesis`), then the app listens automatically.
3. Recognition engine (`voice.js::detectEngine`): Azure Speech with a token from `/api/speech/token`, else the browser's `SpeechRecognition`, else record audio and send it to the server. The pause allowed before an answer ends is 1.6 s, or 2.5 s while describing people or giving names.
4. Each answer returns the next question, example answers ("You can say": tap to answer), and the profile for the **live form**.
5. On completion the app loads the full results (`getPipelineResults`), saves the check to *Recent checks* and the family profile to `localStorage` (`ns-last-profile`), and enables the **Application forms** and **Report** tabs.
6. **Demo families** (under the mic) play scripted lines through the same endpoint.

### Check my eligibility (reuse what we know)

On a scheme's page, **Check my eligibility** navigates to `/` with the scheme id. `VoiceAssistant` starts with the saved profile and `focus_scheme`. The server asks only what's missing, or "क्या कुछ बदला है?" if nothing is missing. It then answers "पात्र हैं" or "अभी पात्र नहीं, इसके लिए ज़रूरी है: …" before the usual results.

## Language

Hindi must be complete: a user who can't read English should never need to.
- UI strings live in a `T = {en, hi}` table in each component.
- Data values go through `utils/i18n.js`. Scheme names show as `name_hi (ACRONYM)`; ration card, caste, education and category have Hindi labels. Places use the `*_hi` Devanagari spellings, with a state-name table as fallback. Server text with a `_hi` twin goes through `localized(obj, field, language)`.
- Server-generated text (questions, reasons, summary, document names, offices, near-miss steps) already arrives in the session language.
- Forms are deliberately bilingual (English / हिन्दी labels, values in both), like real government forms.

## Forms

`formTemplates.js::buildForms(results)` returns a family sheet plus one form per eligible scheme:
- **Common sections:** applicant (with father's/husband's name and a photo box) and address.
- **Scheme sections:**
  - land and khasra (PM-KISAN, KCC, PMFBY, PM-KMY)
  - pregnancy details (PMMVY, JSY)
  - nominee: the spouse, for PMSBY, PMJJBY, APY and PM-SYM
  - student table (scholarships)
  - job-card adults (VB-G RAM G)
  - housing (PMAY-G) and pension details
- **The form is for** the qualifying person: e.g. the pregnant wife for PMMVY.
- **Left blank** (filled at the CSC): Aadhaar, mobile and bank numbers.
- **Page layout** (`ApplicationForms.jsx`): Government of India / ministry header, declaration, "office use only" box and a tear-off acknowledgement slip.

## Dev server

`vite.config.js` serves on port **3000** and proxies `/api` to `http://localhost:8000`. Set `API_PROXY_TARGET` to point the proxy elsewhere (e.g. a dev backend on `:8001`). In Docker, nginx serves the build and proxies `/api` to the backend; on Azure, one container serves both.

```bash
cd nitisarathi-benefits-advisor/frontend-react
npm install
npm run dev      # http://localhost:3000
npm run build    # → dist/
```
