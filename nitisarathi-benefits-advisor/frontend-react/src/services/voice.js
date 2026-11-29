/**
 * Voice engine for the assistant: listen for one utterance, speak a reply.
 *
 * Listening (first available):
 *   1. Azure AI Speech in the browser (token from /api/speech/token): live partial text,
 *      automatic end-of-speech, hi-IN / en-IN
 *   2. The browser's own speech recognition (Chrome/Edge), no key needed
 *   3. Record audio and let the server transcribe it (local speech model), tap to stop
 *
 * Speaking: the server's Azure neural voice when it sends audio, else the browser's voice.
 */
import api from './api'

const LOCALES = { hi: 'hi-IN', en: 'en-IN' }

// Words people say in this conversation: biases Azure Speech toward them
// ("son", not "sun"; "Antyodaya", not "Anchayodhya"; state names)
const PHRASES = [
  'Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar', 'Chhattisgarh', 'Goa', 'Gujarat', 'Haryana',
  'Himachal Pradesh', 'Jharkhand', 'Karnataka', 'Kerala', 'Madhya Pradesh', 'Maharashtra', 'Manipur', 'Meghalaya',
  'Mizoram', 'Nagaland', 'Odisha', 'Punjab', 'Rajasthan', 'Sikkim', 'Tamil Nadu', 'Telangana', 'Tripura',
  'Uttar Pradesh', 'Uttarakhand', 'West Bengal', 'Delhi', 'Jammu and Kashmir',
  'आंध्र प्रदेश', 'असम', 'बिहार', 'छत्तीसगढ़', 'गुजरात', 'हरियाणा', 'हिमाचल प्रदेश', 'झारखंड', 'कर्नाटक', 'केरल',
  'मध्य प्रदेश', 'महाराष्ट्र', 'ओडिशा', 'पंजाब', 'राजस्थान', 'तमिलनाडु', 'तेलंगाना', 'उत्तर प्रदेश', 'उत्तराखंड',
  'पश्चिम बंगाल', 'दिल्ली', 'ज़िला', 'तहसील', 'गाँव',
  'son', 'daughter', 'wife', 'husband', 'mother', 'father', 'grandfather', 'grandmother', 'brother', 'sister',
  'बेटा', 'बेटी', 'पत्नी', 'पति', 'माँ', 'पिता', 'दादा', 'दादी', 'नाना', 'नानी', 'भाई', 'बहन', 'बहू', 'पोता', 'पोती',
  'student', 'homemaker', 'farmer', 'labourer', 'widow', 'pregnant', 'disability',
  'विद्यार्थी', 'गृहिणी', 'किसान', 'मजदूर', 'विधवा', 'गर्भवती', 'दिव्यांग',
  'BPL', 'APL', 'Antyodaya', 'ration card', 'kutcha', 'pucca', 'semi pucca', 'acre', 'acres', 'lakh', 'no land',
  'अंत्योदय', 'बीपीएल', 'एपीएल', 'राशन कार्ड', 'कच्चा', 'पक्का', 'एकड़', 'लाख', 'हज़ार', 'ज़मीन नहीं',
  'SC', 'ST', 'OBC', 'General', 'एससी', 'एसटी', 'ओबीसी', 'सामान्य', 'bank account', 'बैंक खाता'
]

let tokenCache = null // { token, region, expires }
let sdkPromise = null

async function azureToken() {
  if (tokenCache && tokenCache.expires > Date.now()) return tokenCache
  try {
    const { data } = await api.get('/speech/token')
    if (!data.available) return null
    tokenCache = { token: data.token, region: data.region, expires: Date.now() + 8 * 60 * 1000 }
    return tokenCache
  } catch {
    return null
  }
}

function loadSdk() {
  // Loaded only when Azure Speech is available, to keep the first page load small
  sdkPromise = sdkPromise || import('microsoft-cognitiveservices-speech-sdk')
  return sdkPromise
}

const BrowserRecognition = typeof window !== 'undefined' && (window.SpeechRecognition || window.webkitSpeechRecognition)

export async function detectEngine() {
  if (await azureToken()) return 'azure'
  if (BrowserRecognition) return 'browser'
  if (navigator.mediaDevices?.getUserMedia) return 'recorder'
  return 'none'
}

/**
 * Listen for one utterance. Returns a controller { stop(), cancel() };
 * onPartial(text) while speaking, onFinal(text) once (text may be '' if nothing was heard).
 */
export async function listenOnce({ engine, language, pauseMs = 1600, onPartial, onFinal, onError }) {
  const locale = LOCALES[language] || 'en-IN'

  if (engine === 'azure') {
    const auth = await azureToken()
    const sdk = await loadSdk()
    const config = sdk.SpeechConfig.fromAuthorizationToken(auth.token, auth.region)
    config.speechRecognitionLanguage = locale
    // Wait up to 8 s for speech to start. A natural pause (pauseMs) ends the answer: longer while
    // people list their family, so a short breath mid-sentence doesn't cut them off.
    config.setProperty(sdk.PropertyId.SpeechServiceConnection_InitialSilenceTimeoutMs, '8000')
    config.setProperty(sdk.PropertyId.Speech_SegmentationSilenceTimeoutMs, String(pauseMs))
    config.setProperty(sdk.PropertyId.SpeechServiceConnection_EndSilenceTimeoutMs, String(pauseMs))
    const recognizer = new sdk.SpeechRecognizer(config, sdk.AudioConfig.fromDefaultMicrophoneInput())
    const phraseList = sdk.PhraseListGrammar.fromRecognizer(recognizer)
    PHRASES.forEach((phrase) => phraseList.addPhrase(phrase))
    let done = false
    let lastPartial = ''
    const finish = (text) => {
      if (done) return
      done = true
      recognizer.close()
      onFinal(text || '')
    }
    recognizer.recognizing = (_, e) => {
      lastPartial = e.result.text
      onPartial?.(lastPartial)
    }
    recognizer.recognizeOnceAsync(
      (result) => {
        if (result.reason !== sdk.ResultReason.RecognizedSpeech) {
          console.debug('[voice] no speech:', sdk.ResultReason[result.reason],
            result.reason === sdk.ResultReason.NoMatch ? sdk.NoMatchDetails.fromResult(result).reason : result.errorDetails)
        }
        finish(result.reason === sdk.ResultReason.RecognizedSpeech ? result.text : '')
      },
      (err) => {
        done = true
        recognizer.close()
        onError?.(new Error(String(err)))
      }
    )
    return {
      // Tap to finish early: use what was heard so far
      stop: () => finish(lastPartial),
      cancel: () => {
        done = true
        try { recognizer.close() } catch { /* already closed */ }
      }
    }
  }

  if (engine === 'browser') {
    const recognition = new BrowserRecognition()
    recognition.lang = locale
    recognition.interimResults = true
    recognition.continuous = false
    let finalText = ''
    let interim = ''
    let cancelled = false
    recognition.onresult = (event) => {
      interim = ''
      for (let i = event.resultIndex; i < event.results.length; i++) {
        if (event.results[i].isFinal) finalText += event.results[i][0].transcript
        else interim += event.results[i][0].transcript
      }
      onPartial?.((finalText + interim).trim())
    }
    recognition.onerror = (event) => {
      if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
        cancelled = true
        onError?.(new Error('mic-denied'))
      }
    }
    recognition.onend = () => !cancelled && onFinal((finalText || interim).trim())
    recognition.start()
    return {
      stop: () => recognition.stop(),
      cancel: () => {
        cancelled = true
        recognition.abort()
      }
    }
  }

  // Recorder fallback: the caller stops it; the server transcribes
  const { audioService } = await import('./audioService')
  await audioService.startRecording()
  return {
    manual: true,
    stop: async () => {
      const result = await audioService.stopRecording()
      onFinal('', result.base64)
    },
    cancel: () => audioService.cancelRecording()
  }
}

let currentAudio = null

/** Speak a reply. Resolves when finished (or immediately if interrupted). */
export function speak({ audioBase64, text, language }) {
  stopSpeaking()
  return new Promise((resolve) => {
    if (audioBase64) {
      currentAudio = new Audio(`data:audio/ogg;base64,${audioBase64}`)
      currentAudio.onended = resolve
      currentAudio.onerror = resolve
      currentAudio.onpause = resolve
      currentAudio.play().catch(resolve)
      return
    }
    if (!('speechSynthesis' in window) || !text) return resolve()
    const utterance = new SpeechSynthesisUtterance(text.replace(/[*_✅💰🛡️🏦🙏🎤]/gu, ' '))
    utterance.lang = LOCALES[language] || 'en-IN'
    const voice = window.speechSynthesis.getVoices().find((v) => v.lang === utterance.lang)
    if (voice) utterance.voice = voice
    utterance.onend = resolve
    utterance.onerror = resolve
    window.speechSynthesis.speak(utterance)
  })
}

export function stopSpeaking() {
  if (currentAudio) {
    currentAudio.pause()
    currentAudio = null
  }
  if ('speechSynthesis' in window) window.speechSynthesis.cancel()
}
