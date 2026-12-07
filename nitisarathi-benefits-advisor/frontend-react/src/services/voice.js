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
  'SC', 'ST', 'OBC', 'General', 'एससी', 'एसटी', 'ओबीसी', 'सामान्य', 'bank account', 'बैंक खाता',
  'Jaipur', 'Pune', 'Indore', 'Lucknow', 'Patna', 'Bengaluru', 'Hyderabad', 'Mumbai',
  'startup', 'DPIIT', 'Udyam', 'idea stage', 'Pvt Ltd', 'LLP', 'renewable energy', 'electricity', 'solar', 'AI',
  'स्टार्टअप', 'बिजली', 'सोलर', 'उद्यम', 'प्राइवेट लिमिटेड', 'सिर्फ़ आइडिया', 'male', 'female'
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
let browserRecognitionFailed = false

export async function detectEngine() {
  if (await azureToken()) return 'azure'
  if (BrowserRecognition && !browserRecognitionFailed) return 'browser'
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
    recognition.continuous = true
    let finalText = ''
    let interim = ''
    let cancelled = false
    let finished = false
    let silenceTimer = null
    let initialTimer = null

    const clearTimers = () => {
      if (silenceTimer) clearTimeout(silenceTimer)
      if (initialTimer) clearTimeout(initialTimer)
    }

    const finalize = () => {
      if (finished || cancelled) return
      finished = true
      clearTimers()
      try { recognition.stop() } catch { /* ignore */ }
      onFinal((finalText + ' ' + interim).replace(/\s+/g, ' ').trim())
    }

    // Give user up to 10s to start speaking, and `pauseMs` after last word before ending
    initialTimer = setTimeout(() => {
      if (!finalText && !interim) finalize()
    }, 10000)

    const bumpSilenceTimer = () => {
      if (initialTimer) { clearTimeout(initialTimer); initialTimer = null }
      if (silenceTimer) clearTimeout(silenceTimer)
      silenceTimer = setTimeout(finalize, pauseMs)
    }

    recognition.onresult = (event) => {
      let nextFinal = ''
      let nextInterim = ''
      for (let i = 0; i < event.results.length; i++) {
        if (event.results[i].isFinal) nextFinal += event.results[i][0].transcript + ' '
        else nextInterim += event.results[i][0].transcript
      }
      finalText = nextFinal
      interim = nextInterim
      const combined = (finalText + interim).replace(/\s+/g, ' ').trim()
      onPartial?.(combined)
      if (combined) bumpSilenceTimer()
    }
    recognition.onerror = (event) => {
      if (finished || cancelled) return
      if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
        cancelled = true
        finished = true
        clearTimers()
        onError?.(new Error('mic-denied'))
        return
      }
      if (event.error === 'network' || event.error === 'audio-capture' || event.error === 'language-not-supported') {
        browserRecognitionFailed = true
        cancelled = true
        finished = true
        clearTimers()
        onError?.(new Error(`browser-stt-${event.error}`))
      }
    }
    recognition.onend = () => {
      if (!cancelled && !finished) finalize()
    }
    try {
      recognition.start()
    } catch (err) {
      clearTimers()
      browserRecognitionFailed = true
      throw err
    }
    return {
      stop: () => finalize(),
      cancel: () => {
        cancelled = true
        finished = true
        clearTimers()
        try { recognition.abort() } catch { /* ignore */ }
      }
    }
  }

  if (engine === 'none' || !navigator.mediaDevices?.getUserMedia) {
    throw new Error('mic-denied')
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

function formatSpeakText(text, language) {
  let clean = (text || '').replace(/[*_~✅💰🛡️🏦🙏🎤]/gu, ' ').replace(/\s*\/\s*/g, language === 'hi' ? ' या ' : ' or ')
  if (language === 'hi') {
    const map = [
      [/\bDPIIT\b/gi, 'डी पी आई आई टी'],
      [/\bMSME\b/gi, 'एम एस एम ई'],
      [/\bUdyam\b/gi, 'उद्यम'],
      [/\bPMEGP\b/gi, 'पी एम ई जी पी'],
      [/\bLLP\b/gi, 'एल एल पी'],
      [/\bPrivate Limited\b|\bPvt\.?\s*Ltd\.?\b/gi, 'प्राइवेट लिमिटेड'],
      [/\bEV\b/g, 'ई वी'],
      [/\bAI\b/g, 'ए आई'],
      [/\bSC\b/g, 'एस सी'],
      [/\bST\b/g, 'एस टी'],
      [/\bOBC\b/g, 'ओ बी सी'],
      [/\bGeneral\b/gi, 'सामान्य'],
      [/\bBPL\b/gi, 'बी पी एल'],
      [/\bAPL\b/gi, 'ए पी एल'],
      [/\bCSC\b/gi, 'सी एस सी'],
      [/\bFounder\b/gi, 'संस्थापक'],
    ]
    for (const [pat, rep] of map) clean = clean.replace(pat, rep)
  }
  return clean.replace(/\s+/g, ' ').trim()
}

function pickBestVoice(language) {
  const voices = window.speechSynthesis?.getVoices?.() || []
  if (!voices.length) return null
  const prefix = language === 'hi' ? 'hi' : 'en'
  const matching = voices.filter((v) => v.lang && v.lang.toLowerCase().replace('_', '-').startsWith(prefix))
  // Prefer natural/neural/enhanced voices over flat legacy robotic voices
  const naturalOrder = [/google/i, /enhanced|premium|natural|neural|siri/i, /swara|neerja|ananya|kavya|lekha/i]
  if (language === 'hi') {
    for (const rx of naturalOrder) {
      const hit = matching.find((v) => rx.test(v.name))
      if (hit) return hit
    }
    return matching.find((v) => v.lang.toLowerCase().replace('_', '-') === 'hi-in') || matching[0] || null
  }
  const enIn = matching.filter((v) => v.lang.toLowerCase().replace('_', '-') === 'en-in')
  for (const rx of naturalOrder) {
    const hit = enIn.find((v) => rx.test(v.name)) || matching.find((v) => rx.test(v.name))
    if (hit) return hit
  }
  return enIn[0] || matching[0] || null
}

/** Speak a reply. Resolves when finished (or immediately if interrupted). */
export function speak({ audioBase64, text, language }) {
  stopSpeaking()
  return new Promise((resolve) => {
    let settled = false
    const done = () => {
      if (settled) return
      settled = true
      clearTimeout(timer)
      resolve()
    }
    const maxWaitMs = Math.min(35000, Math.max(6000, (text || '').length * 125))
    const timer = setTimeout(done, maxWaitMs)

    if (audioBase64) {
      currentAudio = new Audio(`data:audio/ogg;base64,${audioBase64}`)
      currentAudio.onended = done
      currentAudio.onerror = done
      currentAudio.onpause = done
      currentAudio.play().catch(done)
      return
    }
    if (!('speechSynthesis' in window) || !text) return done()
    try {
      window.speechSynthesis.resume()
      const speakable = formatSpeakText(text, language)
      const utterance = new SpeechSynthesisUtterance(speakable)
      utterance.lang = LOCALES[language] || 'en-IN'
      utterance.rate = language === 'hi' ? 0.98 : 1.02
      utterance.pitch = 1.05
      const voice = pickBestVoice(language)
      if (voice) utterance.voice = voice
      utterance.onend = done
      utterance.onerror = done
      window.speechSynthesis.speak(utterance)
    } catch {
      done()
    }
  })
}

export function stopSpeaking() {
  if (currentAudio) {
    currentAudio.pause()
    currentAudio = null
  }
  if ('speechSynthesis' in window) window.speechSynthesis.cancel()
}
