/**
 * Browser speech service (Web Speech API)
 *
 * Read-aloud (text-to-speech) in the browser, no API keys. Used by the results report.
 * Speech-to-text happens on the server (Azure AI Speech / local speech model) for chat voice notes.
 */

const LOCALES = {
  hi: 'hi-IN',
  mr: 'mr-IN',
  en: 'en-IN'
}

function isSpeechSynthesisSupported() {
  return typeof window !== 'undefined' && 'speechSynthesis' in window
}

function pickVoice(locale) {
  const voices = window.speechSynthesis.getVoices()
  const lang = locale.split('-')[0]
  return (
    voices.find((v) => v.lang === locale) ||
    voices.find((v) => v.lang?.startsWith(lang)) ||
    // Marathi voices are rare; Hindi voices read Devanagari reasonably well
    (lang === 'mr' ? voices.find((v) => v.lang?.startsWith('hi')) : null) ||
    null
  )
}

/** Speak text aloud in the given language. Cancels anything already speaking. */
export function speak(text, language = 'en', { onEnd } = {}) {
  if (!isSpeechSynthesisSupported() || !text) return
  window.speechSynthesis.cancel()

  // Strip markdown-ish symbols so they are not read out
  const clean = text.replace(/[*#_`>|]/g, ' ').replace(/\s+/g, ' ').trim()
  const locale = LOCALES[language] || LOCALES.en
  const utterance = new SpeechSynthesisUtterance(clean)
  utterance.lang = locale
  const voice = pickVoice(locale)
  if (voice) utterance.voice = voice
  utterance.rate = 0.95
  if (onEnd) utterance.onend = onEnd
  window.speechSynthesis.speak(utterance)
}

// Some browsers load voices asynchronously
if (isSpeechSynthesisSupported()) {
  window.speechSynthesis.getVoices()
  window.speechSynthesis.onvoiceschanged = () => window.speechSynthesis.getVoices()
}
