/**
 * Authentication Context
 * Manages user authentication state and provides auth methods
 * Supports both email/password and Aadhaar OTP authentication
 */
import { createContext, useContext, useState, useEffect, useCallback } from 'react'
import api from '../services/api'

const AuthContext = createContext(null)

const TOKEN_KEY = 'nitisarathi_auth_token'
const USER_KEY = 'nitisarathi_user'

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  // Initialize auth state from browser storage
  useEffect(() => {
    const initAuth = async () => {
      const token = localStorage.getItem(TOKEN_KEY)
      const savedUser = localStorage.getItem(USER_KEY)

      if (token && savedUser) {
        try {
          // Verify token is still valid
          const response = await api.get('/auth/me', {
            headers: { Authorization: `Bearer ${token}` }
          })
          setUser(response.data)
          // Update axios default header
          api.defaults.headers.common['Authorization'] = `Bearer ${token}`
        } catch (err) {
          // Token invalid, clear storage
          localStorage.removeItem(TOKEN_KEY)
          localStorage.removeItem(USER_KEY)
          delete api.defaults.headers.common['Authorization']
        }
      }
      setLoading(false)
    }

    initAuth()
  }, [])

  // Request OTP for Aadhaar authentication
  const requestOtp = useCallback(async (aadhaar) => {
    setError(null)
    try {
      const response = await api.post('/auth/request-otp', { aadhaar })
      return { success: true, message: response.data.message }
    } catch (err) {
      const message = err.response?.data?.detail || err.message || 'Failed to send OTP'
      setError(message)
      return { success: false, error: message }
    }
  }, [])

  // Verify OTP and login
  const verifyOtp = useCallback(async (aadhaar, otp) => {
    setError(null)
    try {
      const response = await api.post('/auth/verify-otp', { aadhaar, otp })

      const { user: userData, token } = response.data

      // Store auth data
      localStorage.setItem(TOKEN_KEY, token)
      localStorage.setItem(USER_KEY, JSON.stringify(userData))
      api.defaults.headers.common['Authorization'] = `Bearer ${token}`

      setUser(userData)
      return { success: true, user: userData }
    } catch (err) {
      const message = err.response?.data?.detail || err.message || 'OTP verification failed'
      setError(message)
      return { success: false, error: message }
    }
  }, [])

  // Legacy signup with email/password
  const signup = useCallback(async (email, password, name, phone = null) => {
    setError(null)
    try {
      const response = await api.post('/auth/signup', {
        email,
        password,
        name,
        phone
      })

      const { user: userData, token } = response.data

      // Store auth data
      localStorage.setItem(TOKEN_KEY, token)
      localStorage.setItem(USER_KEY, JSON.stringify(userData))
      api.defaults.headers.common['Authorization'] = `Bearer ${token}`

      setUser(userData)
      return { success: true, user: userData }
    } catch (err) {
      const message = err.response?.data?.detail || err.message || 'Signup failed'
      setError(message)
      return { success: false, error: message }
    }
  }, [])

  // Legacy login with email/password
  const login = useCallback(async (email, password) => {
    setError(null)
    try {
      const response = await api.post('/auth/login', {
        email,
        password
      })

      const { user: userData, token } = response.data

      // Store auth data
      localStorage.setItem(TOKEN_KEY, token)
      localStorage.setItem(USER_KEY, JSON.stringify(userData))
      api.defaults.headers.common['Authorization'] = `Bearer ${token}`

      setUser(userData)
      return { success: true, user: userData }
    } catch (err) {
      const message = err.response?.data?.detail || err.message || 'Login failed'
      setError(message)
      return { success: false, error: message }
    }
  }, [])

  const logout = useCallback(async () => {
    try {
      const token = localStorage.getItem(TOKEN_KEY)
      if (token) {
        await api.post('/auth/logout', null, {
          headers: { Authorization: `Bearer ${token}` }
        })
      }
    } catch (err) {
      // Ignore logout errors
    } finally {
      // Clear client-side state regardless
      localStorage.removeItem(TOKEN_KEY)
      localStorage.removeItem(USER_KEY)
      delete api.defaults.headers.common['Authorization']
      setUser(null)
      setError(null)
    }
  }, [])

  const clearError = useCallback(() => {
    setError(null)
  }, [])

  const value = {
    user,
    loading,
    error,
    isAuthenticated: !!user,
    // Aadhaar OTP methods
    requestOtp,
    verifyOtp,
    // Legacy methods
    signup,
    login,
    logout,
    clearError
  }

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}

export default AuthContext
