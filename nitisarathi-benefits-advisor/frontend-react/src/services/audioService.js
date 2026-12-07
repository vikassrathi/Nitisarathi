/**
 * Audio recording and playback service
 */

class AudioService {
  constructor() {
    this.mediaRecorder = null
    this.audioChunks = []
    this.stream = null
  }

  async startRecording() {
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const preferredTypes = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']
      const mimeType = typeof MediaRecorder !== 'undefined' && typeof MediaRecorder.isTypeSupported === 'function'
        ? preferredTypes.find((t) => MediaRecorder.isTypeSupported(t))
        : null
      this.mediaRecorder = mimeType
        ? new MediaRecorder(this.stream, { mimeType })
        : new MediaRecorder(this.stream)
      this.mimeType = this.mediaRecorder.mimeType || mimeType || 'audio/webm'
      this.audioChunks = []

      this.mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          this.audioChunks.push(event.data)
        }
      }

      this.mediaRecorder.start(100) // Collect data every 100ms
      return true
    } catch (error) {
      console.error('Failed to start recording:', error)
      throw new Error('Microphone access denied')
    }
  }

  async stopRecording() {
    return new Promise((resolve, reject) => {
      if (!this.mediaRecorder) {
        reject(new Error('No recording in progress'))
        return
      }

      this.mediaRecorder.onstop = async () => {
        const audioBlob = new Blob(this.audioChunks, { type: 'audio/webm' })

        // Stop all tracks
        if (this.stream) {
          this.stream.getTracks().forEach(track => track.stop())
        }

        // Convert to base64
        const base64 = await this.blobToBase64(audioBlob)
        resolve({
          blob: audioBlob,
          base64: base64,
          format: 'webm'
        })
      }

      this.mediaRecorder.onerror = (error) => {
        reject(error)
      }

      this.mediaRecorder.stop()
    })
  }

  cancelRecording() {
    if (this.mediaRecorder && this.mediaRecorder.state !== 'inactive') {
      this.mediaRecorder.stop()
    }
    if (this.stream) {
      this.stream.getTracks().forEach(track => track.stop())
    }
    this.audioChunks = []
  }

  blobToBase64(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onloadend = () => {
        const base64 = reader.result.split(',')[1]
        resolve(base64)
      }
      reader.onerror = reject
      reader.readAsDataURL(blob)
    })
  }

  playAudio(base64Audio, format = 'mp3') {
    return new Promise((resolve, reject) => {
      try {
        const audio = new Audio(`data:audio/${format};base64,${base64Audio}`)
        audio.onended = resolve
        audio.onerror = reject
        audio.play()
      } catch (error) {
        reject(error)
      }
    })
  }

  isRecording() {
    return this.mediaRecorder && this.mediaRecorder.state === 'recording'
  }
}

export const audioService = new AudioService()
export default audioService
