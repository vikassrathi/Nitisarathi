/**
 * Login Modal Component
 * Handles user authentication with Aadhaar OTP verification
 */
import { useState, useEffect } from 'react'
import { X, Loader2, AlertCircle, CheckCircle2 } from 'lucide-react'
import { useAuth } from '../../contexts/AuthContext'

function LoginModal({ isOpen, onClose }) {
  const [aadhaarNumber, setAadhaarNumber] = useState('')
  const [otp, setOtp] = useState('')
  const [otpSent, setOtpSent] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [formError, setFormError] = useState('')
  const [successMessage, setSuccessMessage] = useState('')

  const { requestOtp, verifyOtp, error: authError, clearError } = useAuth()

  // Reset form when modal opens/closes
  useEffect(() => {
    if (isOpen) {
      setAadhaarNumber('')
      setOtp('')
      setOtpSent(false)
      setFormError('')
      setSuccessMessage('')
      clearError()
    }
  }, [isOpen, clearError])

  if (!isOpen) return null

  const handleAadhaarChange = (e) => {
    const value = e.target.value.replace(/\D/g, '').slice(0, 12)
    setAadhaarNumber(value)
    setFormError('')
  }

  const handleOtpChange = (e) => {
    const value = e.target.value.replace(/\D/g, '').slice(0, 6)
    setOtp(value)
    setFormError('')
  }

  const formatAadhaar = (value) => {
    // Format as XXXX-XXXX-XXXX
    const cleaned = value.replace(/\D/g, '')
    const match = cleaned.match(/^(\d{0,4})(\d{0,4})(\d{0,4})$/)
    if (match) {
      const parts = [match[1], match[2], match[3]].filter(Boolean)
      return parts.join('-')
    }
    return value
  }

  const handleSendOtp = async () => {
    if (aadhaarNumber.length !== 12) {
      setFormError('Please enter a valid 12-digit Aadhaar number')
      return
    }

    setIsSubmitting(true)
    setFormError('')

    try {
      const result = await requestOtp(aadhaarNumber)
      if (result.success) {
        setOtpSent(true)
        setSuccessMessage(`OTP sent to mobile linked with Aadhaar ${formatAadhaar(aadhaarNumber)}`)
      } else {
        setFormError(result.error)
      }
    } catch (err) {
      setFormError('Failed to send OTP. Please try again.')
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleVerifyOtp = async (e) => {
    e.preventDefault()

    if (otp.length !== 6) {
      setFormError('Please enter a valid 6-digit OTP')
      return
    }

    setIsSubmitting(true)
    setFormError('')

    try {
      const result = await verifyOtp(aadhaarNumber, otp)
      if (result.success) {
        onClose()
      } else {
        setFormError(result.error)
      }
    } catch (err) {
      setFormError('OTP verification failed. Please try again.')
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleResendOtp = () => {
    setOtp('')
    setSuccessMessage('')
    handleSendOtp()
  }

  const displayError = formError || authError

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={onClose}
      />

      {/* Modal */}
      <div className="relative bg-white rounded-xl shadow-2xl w-full max-w-md mx-4 overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b">
          <h2 className="text-xl font-semibold text-text-dark">
            {otpSent ? 'Verify OTP' : 'Login with Aadhaar'}
          </h2>
          <button
            onClick={onClose}
            className="p-2 hover:bg-gray-100 rounded-full transition-colors"
          >
            <X size={20} className="text-text-muted" />
          </button>
        </div>

        {/* Form */}
        <form onSubmit={handleVerifyOtp} className="p-6 space-y-4">
          {/* Success Message */}
          {successMessage && (
            <div className="flex items-center gap-2 p-3 bg-green-50 border border-green-200 rounded-lg text-green-700 text-sm">
              <CheckCircle2 size={18} />
              <span>{successMessage}</span>
            </div>
          )}

          {/* Error Message */}
          {displayError && (
            <div className="flex items-center gap-2 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
              <AlertCircle size={18} />
              <span>{displayError}</span>
            </div>
          )}

          <div className="rounded-lg bg-warning/10 border border-warning/30 px-3 py-2 text-xs text-amber-800">
            Demo login: the OTP check is simulated. Do not enter a real Aadhaar number.
            You can check schemes without logging in.
          </div>

          {/* Aadhaar Number Input */}
          <div>
            <label htmlFor="aadhaar" className="block text-sm font-medium text-text-dark mb-1">
              Aadhaar Number
            </label>
            <input
              type="text"
              id="aadhaar"
              value={formatAadhaar(aadhaarNumber)}
              onChange={handleAadhaarChange}
              className="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-orange focus:border-transparent outline-none transition-all font-mono text-lg tracking-wider"
              placeholder="XXXX-XXXX-XXXX"
              disabled={isSubmitting || otpSent}
              maxLength={14}
            />
            <p className="mt-1 text-xs text-text-muted">
              Enter your 12-digit Aadhaar number
            </p>
          </div>

          {/* OTP Input (shown after OTP sent) */}
          {otpSent && (
            <div>
              <label htmlFor="otp" className="block text-sm font-medium text-text-dark mb-1">
                Enter OTP
              </label>
              <input
                type="text"
                id="otp"
                value={otp}
                onChange={handleOtpChange}
                className="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-orange focus:border-transparent outline-none transition-all font-mono text-lg tracking-widest text-center"
                placeholder="------"
                disabled={isSubmitting}
                maxLength={6}
                autoFocus
              />
              <div className="mt-2 flex justify-between items-center">
                <p className="text-xs text-text-muted">
                  Enter the 6-digit OTP sent to your mobile
                </p>
                <button
                  type="button"
                  onClick={handleResendOtp}
                  disabled={isSubmitting}
                  className="text-xs text-primary-orange hover:underline disabled:opacity-50"
                >
                  Resend OTP
                </button>
              </div>
            </div>
          )}

          {/* Action Button */}
          {!otpSent ? (
            <button
              type="button"
              onClick={handleSendOtp}
              disabled={isSubmitting || aadhaarNumber.length !== 12}
              className="w-full py-3 bg-primary-orange text-white rounded-lg font-medium hover:bg-primary-orange/90 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center justify-center gap-2"
            >
              {isSubmitting ? (
                <>
                  <Loader2 size={20} className="animate-spin" />
                  <span>Sending OTP...</span>
                </>
              ) : (
                <span>Send OTP</span>
              )}
            </button>
          ) : (
            <button
              type="submit"
              disabled={isSubmitting || otp.length !== 6}
              className="w-full py-3 bg-primary-orange text-white rounded-lg font-medium hover:bg-primary-orange/90 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center justify-center gap-2"
            >
              {isSubmitting ? (
                <>
                  <Loader2 size={20} className="animate-spin" />
                  <span>Verifying...</span>
                </>
              ) : (
                <span>Verify & Login</span>
              )}
            </button>
          )}

          {/* Change Aadhaar */}
          {otpSent && (
            <p className="text-center text-sm text-text-muted">
              Wrong Aadhaar?{' '}
              <button
                type="button"
                onClick={() => {
                  setOtpSent(false)
                  setOtp('')
                  setSuccessMessage('')
                  setFormError('')
                }}
                className="text-primary-orange font-medium hover:underline"
              >
                Change number
              </button>
            </p>
          )}

          {/* Info */}
          <div className="mt-4 p-3 bg-gray-50 rounded-lg">
            <p className="text-xs text-text-muted text-center">
              By continuing, you agree to verify your identity using Aadhaar OTP.
              This is a placeholder implementation for demonstration purposes.
            </p>
          </div>
        </form>
      </div>
    </div>
  )
}

export default LoginModal
