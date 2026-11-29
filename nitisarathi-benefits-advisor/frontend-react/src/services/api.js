/**
 * API service for NitiSarathi backend
 * Handles communication with the contract-driven orchestrator
 */
import axios from 'axios'

const API_BASE_URL = import.meta.env.VITE_API_URL || '/api'

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json'
  },
  timeout: 60000 // 60 second timeout for LLM calls
})

// Response interceptor for error handling
api.interceptors.response.use(
  (response) => response,
  (error) => {
    // Extract meaningful error message
    const message = error.response?.data?.detail ||
                   error.response?.data?.message ||
                   error.message ||
                   'An error occurred'

    console.error('API Error:', message)
    return Promise.reject(new Error(message))
  }
)

export async function getSession(sessionId) {
  const response = await api.get(`/chat/session/${sessionId}`)
  return response.data
}

// Schemes
export async function getSchemes({ category, level, search, page = 1, pageSize = 20 } = {}) {
  const params = new URLSearchParams()
  if (category) params.append('category', category)
  if (level) params.append('level', level)
  if (search) params.append('search', search)
  params.append('page', page)
  params.append('page_size', pageSize)

  const response = await api.get(`/schemes?${params.toString()}`)
  return response.data
}

export async function getScheme(schemeId) {
  const response = await api.get(`/schemes/${schemeId}`)
  return response.data
}

export async function getCategories() {
  const response = await api.get('/schemes/categories')
  return response.data
}

/**
 * Get pipeline results for a completed session
 * Works with both old and new response formats
 */
export async function getPipelineResults(sessionId) {
  try {
    // Try the session endpoint first (which now includes results for complete sessions)
    const session = await getSession(sessionId)

    if (session.results || session.is_complete) {
      return {
        final_schemes: session.results?.final_schemes || [],
        total_benefit: session.results?.total_benefit || 0,
        documents_required: session.results?.documents_required || [],
        roadmap_steps: session.results?.roadmap_steps || [],
        near_miss_schemes: session.results?.near_miss_schemes || [],
        alternate_schemes: session.results?.alternate_schemes || [],
        benefit_breakdown: session.results?.benefit_breakdown || {},
        application_plan: session.results?.application_plan || [],
        optimization_summary: session.results?.optimization_summary || {},
        explanation: session.results?.explanation || '',
        profile: session.profile
      }
    }

    return null
  } catch (error) {
    console.error('Failed to get pipeline results:', error)
    throw error
  }
}

// Health Check
export async function healthCheck() {
  const response = await api.get('/health')
  return response.data
}

// Document Upload
export async function uploadDocument(sessionId, documentType, files) {
  const formData = new FormData()
  formData.append('session_id', sessionId)
  formData.append('document_type', documentType)

  // Handle both single file and array of files
  const fileArray = Array.isArray(files) ? files : [files]
  fileArray.forEach(file => {
    formData.append('files', file)
  })

  const response = await api.post('/documents/upload', formData, {
    headers: {
      'Content-Type': 'multipart/form-data'
    }
  })
  return response.data
}

export async function getDocumentStatus(sessionId) {
  const response = await api.get(`/documents/status/${sessionId}`)
  return response.data
}

export async function deleteDocument(sessionId, documentType) {
  const response = await api.delete(`/documents/${sessionId}/${documentType}`)
  return response.data
}

// Voice assistant: one spoken turn (transcript or audio) -> reply, live form, voice
export async function assistantTurn({ sessionKey, language, text, audioBase64, start = false, voiceReply = true, profile, focusScheme }) {
  const response = await api.post('/assistant/turn', {
    session_key: sessionKey,
    language,
    text: text || null,
    audio_base64: audioBase64 || null,
    start,
    voice_reply: voiceReply,
    profile: start && profile ? profile : null,
    focus_scheme: start && focusScheme ? focusScheme : null
  }, { timeout: 120000 })
  return response.data
}

// Government scheme news (PIB + news search), in the chosen language
export async function getNews(language) {
  const response = await api.get('/news', { params: { language }, timeout: 30000 })
  return response.data
}

export default api
