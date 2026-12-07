/**
 * Unified Read-Aloud service: prefers expressive server neural TTS (/api/assistant/speak),
 * seamlessly falling back to enhanced browser Web Speech if server audio isn't available.
 */
import api from './api'
import { speak as speakWithEngine, stopSpeaking } from './voice'

export async function speak(text, language = 'en', { onEnd } = {}) {
  if (!text) return
  stopSpeaking()
  let audioBase64 = null
  try {
    const { data } = await api.post('/assistant/speak', { text, language }, { timeout: 12000 })
    audioBase64 = data?.audio_base64 || null
  } catch {
    // Fallback cleanly to local voice when server TTS is offline
  }
  await speakWithEngine({ audioBase64, text, language })
  onEnd?.()
}
