import { useState, useEffect, useRef, forwardRef, useImperativeHandle } from 'react'
import { Mic, Square, Loader2, Volume2, VolumeX } from 'lucide-react'
import { assistantTurn } from '../../services/api'
import { detectEngine, listenOnce, speak, stopSpeaking } from '../../services/voice'

const T = {
  en: {
    tapToStart: 'Tap the mic and start speaking', listening: 'Listening… speak now', thinking: 'Understanding…',
    speaking: 'Speaking… tap the mic to interrupt', idle: 'Tap the mic to answer', youCanSay: 'You can say',
    heard: 'You said', notHeard: "I didn't hear anything. Tap the mic and try again.", micDenied: 'Microphone access is blocked. Allow it in the browser and try again.',
    tapToStop: 'Tap ■ when you finish speaking', done: 'All done! See your application forms.',
    voiceOn: 'Voice replies on', voiceOff: 'Voice replies off', error: 'Something went wrong. Tap the mic to try again.'
  },
  hi: {
    tapToStart: 'माइक दबाइए और बोलना शुरू कीजिए', listening: 'सुन रहे हैं… अब बोलिए', thinking: 'समझ रहे हैं…',
    speaking: 'बोल रहे हैं… बीच में बोलने के लिए माइक दबाएँ', idle: 'जवाब देने के लिए माइक दबाइए', youCanSay: 'आप ऐसे बोल सकते हैं',
    heard: 'आपने कहा', notHeard: 'कुछ सुनाई नहीं दिया। माइक दबाकर फिर से बोलिए।', micDenied: 'माइक की अनुमति बंद है। ब्राउज़र में अनुमति देकर फिर कोशिश करें।',
    tapToStop: 'बोलना ख़त्म हो जाए तो ■ दबाइए', done: 'हो गया! अपने आवेदन फ़ॉर्म देखिए।',
    voiceOn: 'आवाज़ में जवाब चालू', voiceOff: 'आवाज़ में जवाब बंद', error: 'कुछ गड़बड़ हुई। माइक दबाकर फिर कोशिश करें।'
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
  const [voiceOn, setVoiceOn] = useState(true)
  const [manualStop, setManualStop] = useState(false)
  const pendingRef = useRef(null)

  const sessionKey = useRef(`web-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`)
  const engineRef = useRef(null)
  const listenerRef = useRef(null)
  const startedRef = useRef(false)
  const activeRef = useRef(true) // false after unmount / demo
  const voiceOnRef = useRef(true)
  const completeRef = useRef(false)

  useEffect(() => { voiceOnRef.current = voiceOn }, [voiceOn])
  useEffect(() => { onBusyChange?.(phase === 'thinking' || phase === 'listening') }, [phase])
  useEffect(() => () => {
    activeRef.current = false
    listenerRef.current?.cancel()
    stopSpeaking()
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
    if (data.profile) onProfile?.(data.profile)
    if (data.complete) {
      completeRef.current = true
      setComplete(true)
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
        // Describing people takes longer: allow longer pauses before the answer ends
        pauseMs: ['other_members', 'name', 'special_situations'].includes(pendingRef.current) || /^(names|details):/.test(pendingRef.current || '') ? 2500 : 1600,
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
    if (phase === 'speaking') stopSpeaking() // barge in
    if (!startedRef.current) begin()
    else listen()
  }

  useImperativeHandle(ref, () => ({
    // Play a demo family through the real pipeline (text in, no listening)
    async runDemo(family) {
      listenerRef.current?.cancel()
      stopSpeaking()
      const lines = (llmEnabled && family.spoken?.[language]) || family.answers
      startedRef.current = true
      setPhase('thinking')
      let data = await assistantTurn({ sessionKey: sessionKey.current, language, start: true, voiceReply: false })
      applyTurn(data)
      for (const line of lines) {
        if (!activeRef.current || completeRef.current) break
        setPhase('thinking')
        data = await assistantTurn({ sessionKey: sessionKey.current, language, text: line, voiceReply: false })
        applyTurn(data, line)
        await new Promise((r) => setTimeout(r, 350))
      }
      setPhase('idle')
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
      {/* Current question */}
      <div className="w-full max-w-2xl min-h-[120px] flex flex-col justify-end mb-6">
        {rest.length > 0 && (
          history.some((m) => m.role === 'user')
            ? <p className="text-sm text-success mb-2">✓ {ack}</p>
            : <p className="text-sm text-text-muted mb-2">{ack}</p>
        )}
        <p className="text-xl sm:text-2xl font-semibold text-text-dark leading-snug whitespace-pre-line">
          {question.replace(/[*_]/g, '') || t.tapToStart}
        </p>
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

      <button
        onClick={() => { setVoiceOn(!voiceOn); if (voiceOn) stopSpeaking() }}
        className="mt-6 inline-flex items-center gap-1.5 text-xs text-text-muted hover:text-text-dark"
      >
        {voiceOn ? <Volume2 size={14} /> : <VolumeX size={14} />} {voiceOn ? t.voiceOn : t.voiceOff}
      </button>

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
