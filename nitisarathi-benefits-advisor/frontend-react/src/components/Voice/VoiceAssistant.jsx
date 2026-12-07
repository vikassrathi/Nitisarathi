import { useState, useEffect, useRef, forwardRef, useImperativeHandle } from 'react'
import { Mic, Square, Loader2, Volume2, VolumeX, Upload } from 'lucide-react'
import { assistantTurn, uploadDocument } from '../../services/api'
import { detectEngine, listenOnce, speak, stopSpeaking } from '../../services/voice'
import { formatRupeesShort } from '../../utils/format'

const T = {
  en: {
    tapToStart: 'Tap the mic and start speaking', listening: 'Listening… speak now', thinking: 'Understanding…',
    speaking: 'Speaking… tap the mic to interrupt', idle: 'Tap the mic to answer', youCanSay: 'You can say',
    heard: 'You said', notHeard: "I didn't hear anything. Tap the mic and try again.", micDenied: 'Microphone access is blocked. Allow it in the browser and try again.',
    tapToStop: 'Tap ■ when you finish speaking', done: 'All done! See your application forms.',
    voiceOn: 'Voice replies on', voiceOff: 'Voice replies off', error: 'Something went wrong. Tap the mic to try again.',
    uploadDoc: 'Upload certificate / ID', uploading: 'Reading document…', uploadedOk: (doc) => `Read ${doc} & pre-filled form`
  },
  hi: {
    tapToStart: 'माइक दबाइए और बोलना शुरू कीजिए', listening: 'सुन रहे हैं… अब बोलिए', thinking: 'समझ रहे हैं…',
    speaking: 'बोल रहे हैं… बीच में बोलने के लिए माइक दबाएँ', idle: 'जवाब देने के लिए माइक दबाइए', youCanSay: 'आप ऐसे बोल सकते हैं',
    heard: 'आपने कहा', notHeard: 'कुछ सुनाई नहीं दिया। माइक दबाकर फिर से बोलिए।', micDenied: 'माइक की अनुमति बंद है। ब्राउज़र में अनुमति देकर फिर कोशिश करें।',
    tapToStop: 'बोलना ख़त्म हो जाए तो ■ दबाइए', done: 'हो गया! अपने आवेदन फ़ॉर्म देखिए।',
    voiceOn: 'आवाज़ में जवाब चालू', voiceOff: 'आवाज़ में जवाब बंद', error: 'कुछ गड़बड़ हुई। माइक दबाकर फिर कोशिश करें।',
    uploadDoc: 'प्रमाणपत्र / दस्तावेज़ अपलोड करें', uploading: 'दस्तावेज़ पढ़ा जा रहा है…', uploadedOk: (doc) => `${doc} पढ़कर फ़ॉर्म भर दिया गया`
  }
}

/**
 * Hands-free voice conversation: the assistant speaks, then listens; each answer
 * fills the form (shown next to it). One session per mount.
 */
const VoiceAssistant = forwardRef(function VoiceAssistant(
  { language, llmEnabled, onProfile, onComplete, onBusyChange, knownProfile, focusScheme }, ref
) {
  const t = T[language] || T.en
  const [phase, setPhase] = useState('idle') // idle | listening | thinking | speaking
  const [partial, setPartial] = useState('')
  const [reply, setReply] = useState('')
  const [hints, setHints] = useState([])
  const [history, setHistory] = useState([])
  const [notice, setNotice] = useState('')
  const [complete, setComplete] = useState(false)
  const [summary, setSummary] = useState(null)
  const [voiceOn, setVoiceOn] = useState(true)
  const [manualStop, setManualStop] = useState(false)
  const [uploadingDoc, setUploadingDoc] = useState(false)
  const [docBanner, setDocBanner] = useState('')
  const pendingRef = useRef(null)
  const fileInputRef = useRef(null)
  const trackRef = useRef('family')

  const sessionKey = useRef(`web-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`)
  const engineRef = useRef(null)
  const listenerRef = useRef(null)
  const startedRef = useRef(false)
  const activeRef = useRef(true) // false after unmount / demo
  const voiceOnRef = useRef(true)
  const completeRef = useRef(false)
  const demoRunIdRef = useRef(0)

  useEffect(() => { voiceOnRef.current = voiceOn }, [voiceOn])
  useEffect(() => { onBusyChange?.(phase === 'thinking' || phase === 'listening') }, [phase])
  useEffect(() => {
    activeRef.current = true
    return () => {
      activeRef.current = false
      listenerRef.current?.cancel()
      stopSpeaking()
    }
  }, [])

  const engine = async () => {
    engineRef.current = engineRef.current || (await detectEngine())
    return engineRef.current
  }

  const applyTurn = (data, userText) => {
    if (userText) setHistory((h) => [...h, { role: 'user', text: userText }])
    setHistory((h) => [...h, { role: 'assistant', text: data.reply }])
    setReply(data.reply)
    setHints(data.hints || [])
    pendingRef.current = data.pending_field
    if (data.profile) {
      if (data.profile.track) trackRef.current = data.profile.track
      onProfile?.(data.profile)
    }
    if (data.complete) {
      completeRef.current = true
      setComplete(true)
      setSummary(data.result || null)
      onComplete?.(data.session_id, data.result)
    }
  }

  // Speak the reply, then (hands-free) listen for the answer
  const speakThenListen = async (data, { listenAfter = true } = {}) => {
    if (!activeRef.current) return
    if (voiceOnRef.current) {
      setPhase('speaking')
      await speak({ audioBase64: data.audio_base64, text: data.reply, language })
    }
    if (!activeRef.current) return
    if (listenAfter && !completeRef.current) listen()
    else setPhase('idle')
  }

  const send = async ({ text, audioBase64 }) => {
    setPhase('thinking')
    setPartial('')
    setNotice('')
    try {
      const data = await assistantTurn({
        sessionKey: sessionKey.current, language, text, audioBase64, voiceReply: voiceOnRef.current
      })
      applyTurn(data, text || data.heard)
      await speakThenListen(data)
    } catch {
      setNotice(t.error)
      setPhase('idle')
    }
  }

  const listen = async () => {
    stopSpeaking()
    setNotice('')
    setPartial('')
    setPhase('listening')
    try {
      const kind = await engine()
      listenerRef.current = await listenOnce({
        engine: kind,
        language,
        // Give comfortable time to speak multi-word answers (city + state, startup info, family)
        pauseMs: ['state', 'district', 'sector', 'entity_type', 'registrations', 'founder_profile', 'other_members', 'name', 'special_situations'].includes(pendingRef.current) || /^(names|details):/.test(pendingRef.current || '') ? 3800 : 2800,
        onPartial: setPartial,
        onFinal: (text, audioBase64) => {
          listenerRef.current = null
          setManualStop(false)
          if (!activeRef.current) return
          if (text || audioBase64) send({ text, audioBase64 })
          else {
            setNotice(t.notHeard)
            setPhase('idle')
          }
        },
        onError: (err) => {
          if (err?.message?.startsWith('browser-stt-')) {
            engineRef.current = null
            listen()
            return
          }
          setNotice(err.message === 'mic-denied' ? t.micDenied : t.error)
          setPhase('idle')
        }
      })
      setManualStop(Boolean(listenerRef.current?.manual))
    } catch {
      setNotice(t.micDenied)
      setPhase('idle')
    }
  }

  const begin = async () => {
    startedRef.current = true
    setPhase('thinking')
    try {
      const data = await assistantTurn({
        sessionKey: sessionKey.current, language, start: true, voiceReply: voiceOnRef.current,
        profile: knownProfile, focusScheme
      })
      applyTurn(data)
      await speakThenListen(data)
    } catch {
      setNotice(t.error)
      setPhase('idle')
    }
  }

  const onMic = () => {
    if (phase === 'thinking') return
    if (phase === 'listening') {
      listenerRef.current?.stop() // finish this answer now
      return
    }
    if (phase === 'speaking') {
      stopSpeaking() // barge in: speakThenListen() resumes directly into listen()
      return
    }
    if (!startedRef.current) begin()
    else listen()
  }

  useImperativeHandle(ref, () => ({
    // Play a demo family/startup cleanly to completion and speak the final summary when Voice is on
    async runDemo(family) {
      const runId = ++demoRunIdRef.current
      listenerRef.current?.cancel()
      stopSpeaking()
      // Always start demos on a fresh session key so prior chats/uploads never interfere,
      // and use deterministic turn answers that succeed both with and without cloud LLM access.
      sessionKey.current = `web-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
      const lines = family.answers || family.spoken?.[language] || []
      const safetyReplies = {
        review: 'no, check now',
        other_members: 'no more',
        special_situations: 'none',
        has_bank_account: 'yes',
        ration_card_type: 'APL',
        land_acres: '0',
        education: 'graduate',
      }
      startedRef.current = true
      completeRef.current = false
      setComplete(false)
      setSummary(null)
      setHistory([])
      setNotice('')
      setDocBanner('')
      setPartial('')
      setPhase('thinking')
      let data = await assistantTurn({
        sessionKey: sessionKey.current, language, start: true, voiceReply: false,
        track: family.track || 'family'
      })
      if (!activeRef.current || demoRunIdRef.current !== runId) return
      applyTurn(data)
      await new Promise((r) => setTimeout(r, 150))
      for (const line of lines) {
        if (!activeRef.current || demoRunIdRef.current !== runId || completeRef.current) break
        setPhase('thinking')
        data = await assistantTurn({
          sessionKey: sessionKey.current, language, text: line, voiceReply: voiceOnRef.current
        })
        if (!activeRef.current || demoRunIdRef.current !== runId) return
        applyTurn(data, line)
        if (data.complete) break
        await new Promise((r) => setTimeout(r, 220))
      }
      // Safety net in case a live LLM understanding turn asks a follow-up confirmation
      for (let extra = 0; !completeRef.current && extra < 3 && data?.pending_field; extra++) {
        if (!activeRef.current || demoRunIdRef.current !== runId) return
        const fallback = safetyReplies[data.pending_field] || 'no more'
        setPhase('thinking')
        data = await assistantTurn({
          sessionKey: sessionKey.current, language, text: fallback, voiceReply: voiceOnRef.current
        })
        if (!activeRef.current || demoRunIdRef.current !== runId) return
        applyTurn(data, fallback)
        if (!data.complete) await new Promise((r) => setTimeout(r, 180))
      }
      if (data?.complete && voiceOnRef.current && activeRef.current && demoRunIdRef.current === runId) {
        setPhase('speaking')
        await speak({ audioBase64: data.audio_base64, text: data.reply, language })
      }
      if (demoRunIdRef.current === runId) setPhase('idle')
    }
  }))

  // Restart when the language changes before the conversation began
  useEffect(() => {
    if (startedRef.current && history.length <= 1) {
      startedRef.current = false
      setHistory([])
      setReply('')
    }
  }, [language])

  const [ack, ...rest] = (reply || '').replace(/[*_]/g, '').split('\n')
  const question = rest.length ? rest.join('\n') : ack
  const statusText = phase === 'listening' ? (manualStop ? t.tapToStop : t.listening)
    : phase === 'thinking' ? t.thinking : phase === 'speaking' ? t.speaking
    : complete ? t.done : startedRef.current ? t.idle : t.tapToStart

  return (
    <div className="flex flex-col items-center text-center">
      {/* Current question or clean completion confirmation */}
      <div className="w-full max-w-2xl min-h-[96px] flex flex-col justify-end mb-5">
        {complete ? (
          <div className="text-center py-2">
            <p className="text-xl sm:text-2xl font-bold text-text-dark">
              {summary?.schemes != null
                ? (language === 'hi' ? `आप ${summary.schemes} योजनाओं के लिए पात्र हैं` : `You are eligible for ${summary.schemes} schemes`)
                : (ack || '').replace(/[:：]\s*$/, '')}
            </p>
            {summary && (summary.total_package > 0 || summary.direct_total > 0 || summary.estimated_lifetime_benefit > 0) && (
              <p className="text-sm sm:text-base font-semibold text-primary-orange mt-1">
                {[
                  summary.total_package > 0 ? `${language === 'hi' ? 'कुल पात्र पैकेज' : 'Total eligible package'}: ₹${formatRupeesShort(summary.total_package)}` : null,
                  summary.direct_total > 0 ? `${language === 'hi' ? 'सीधा लाभ' : 'Direct benefit'}: ₹${formatRupeesShort(summary.direct_total)}` : null,
                  summary.estimated_lifetime_benefit > 0 ? `${language === 'hi' ? 'आजीवन लाभ' : 'Est. lifetime'}: ₹${formatRupeesShort(summary.estimated_lifetime_benefit)}` : null,
                ].filter(Boolean).join(' · ')}
              </p>
            )}
            <p className="text-sm text-success mt-1">{t.done}</p>
          </div>
        ) : (
          <>
            {rest.length > 0 && (
              history.some((m) => m.role === 'user')
                ? <p className="text-sm text-success mb-2">✓ {ack}</p>
                : <p className="text-sm text-text-muted mb-2">{ack}</p>
            )}
            <p className="text-xl sm:text-2xl font-semibold text-text-dark leading-snug whitespace-pre-line">
              {question.replace(/[*_]/g, '') || t.tapToStart}
            </p>
          </>
        )}
      </div>

      {/* Mic orb */}
      <button
        onClick={onMic}
        disabled={phase === 'thinking' || complete}
        aria-label={statusText}
        className={`relative w-28 h-28 sm:w-32 sm:h-32 rounded-full flex items-center justify-center text-white shadow-xl transition-all
          disabled:opacity-60 ${phase === 'listening' ? 'bg-error scale-105' : phase === 'speaking' ? 'bg-info' : 'bg-primary-orange hover:scale-105'}`}
      >
        {phase === 'listening' && <span className="absolute inset-0 rounded-full bg-error/40 animate-ping" />}
        {phase === 'speaking' && <span className="absolute -inset-2 rounded-full border-4 border-info/40 animate-pulse" />}
        {phase === 'thinking' ? <Loader2 size={40} className="animate-spin" />
          : phase === 'listening' ? <Square size={34} className="relative" />
          : phase === 'speaking' ? <Volume2 size={42} className="relative" />
          : <Mic size={46} className="relative" />}
      </button>
      <p className="mt-4 text-sm font-medium text-text-dark">{statusText}</p>

      {/* Live transcript */}
      <p className="mt-2 min-h-[28px] max-w-xl text-lg text-primary-orange italic">{partial && `“${partial}”`}</p>
      {notice && <p className="mt-1 text-sm text-error">{notice}</p>}

      {/* What you can say */}
      {hints.length > 0 && phase !== 'thinking' && !complete && (
        <div className="mt-4">
          <p className="text-xs text-text-muted mb-2">{t.youCanSay}:</p>
          <div className="flex flex-wrap justify-center gap-2">
            {hints.map((h) => (
              <button
                key={h}
                onClick={() => send({ text: h.replace(/^✅\s*/, '') })}
                className="rounded-full border border-border-light bg-white px-3 py-1 text-sm text-text-dark hover:border-primary-orange"
              >
                “{h.replace(/^✅\s*/, '')}”
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-center gap-4">
        <button
          onClick={() => { setVoiceOn(!voiceOn); if (voiceOn) stopSpeaking() }}
          className="inline-flex items-center gap-1.5 text-xs text-text-muted hover:text-text-dark"
        >
          {voiceOn ? <Volume2 size={14} /> : <VolumeX size={14} />} {voiceOn ? t.voiceOn : t.voiceOff}
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,image/*"
          className="hidden"
          onChange={async (e) => {
            const file = e.target.files?.[0]
            e.target.value = ''
            if (!file) return
            setUploadingDoc(true)
            setDocBanner('')
            setNotice('')
            try {
              const res = await uploadDocument({ file, sessionKey: sessionKey.current, track: trackRef.current })
              if (res.profile) onProfile?.(res.profile)
              const niceDoc = (res.doc_type || 'document').replace(/_/g, ' ')
              const prefilledCount = (res.prefilled_fields || []).length
              setDocBanner(`${t.uploadedOk(niceDoc)}${prefilledCount ? ` (${prefilledCount})` : ''}`)
            } catch {
              setNotice(t.error)
            } finally {
              setUploadingDoc(false)
            }
          }}
        />
        <button
          type="button"
          disabled={uploadingDoc || complete}
          onClick={() => fileInputRef.current?.click()}
          className="inline-flex items-center gap-1.5 rounded-full border border-border-light bg-white px-3 py-1 text-xs font-medium text-text-dark hover:border-primary-orange disabled:opacity-50"
        >
          {uploadingDoc ? <Loader2 size={13} className="animate-spin" /> : <Upload size={13} />}
          {uploadingDoc ? t.uploading : t.uploadDoc}
        </button>
      </div>
      {docBanner && <p className="mt-2 text-xs font-medium text-success">✓ {docBanner}</p>}

      {/* Conversation so far */}
      {history.length > 1 && (
        <div className="mt-6 w-full max-w-2xl text-left space-y-2">
          {history.slice(0, -1).slice(-8).map((m, i) => (
            <div key={i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <p className={`max-w-[85%] rounded-xl px-3 py-1.5 text-sm whitespace-pre-line ${
                m.role === 'user' ? 'bg-primary-orange/10 text-text-dark' : 'bg-white text-text-muted shadow-sm'
              }`}>
                {m.role === 'user' && <span className="mr-1">🎤</span>}{m.text.replace(/[*_]/g, '')}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  )
})

export default VoiceAssistant
