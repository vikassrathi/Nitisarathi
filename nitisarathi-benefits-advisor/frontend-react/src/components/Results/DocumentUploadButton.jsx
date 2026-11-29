import { useState, useRef, useCallback } from 'react'
import { Upload, CheckCircle, AlertCircle, Loader2, X, FileText } from 'lucide-react'
import { uploadDocument } from '../../services/api'

// Allowed file types and max size
const ALLOWED_TYPES = ['application/pdf', 'image/jpeg', 'image/jpg', 'image/png']
const ALLOWED_EXTENSIONS = ['.pdf', '.jpg', '.jpeg', '.png']
const MAX_FILE_SIZE = 5 * 1024 * 1024 // 5MB

function DocumentUploadButton({ documentType, sessionId, onUploadComplete, initialStatus = 'pending' }) {
  const [status, setStatus] = useState(initialStatus) // 'pending', 'uploading', 'uploaded', 'error'
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState(null)
  const [uploadedFiles, setUploadedFiles] = useState([])
  const [isDragging, setIsDragging] = useState(false)
  const fileInputRef = useRef(null)

  const validateFiles = (files) => {
    const validFiles = []
    const errors = []

    for (const file of files) {
      // Check file type
      const ext = '.' + file.name.toLowerCase().split('.').pop()
      if (!ALLOWED_EXTENSIONS.includes(ext) && !ALLOWED_TYPES.includes(file.type)) {
        errors.push(`${file.name}: Invalid file type. Allowed: PDF, JPG, PNG`)
        continue
      }

      // Check file size
      if (file.size > MAX_FILE_SIZE) {
        errors.push(`${file.name}: File too large. Maximum size: 5MB`)
        continue
      }

      validFiles.push(file)
    }

    return { validFiles, errors }
  }

  const handleUpload = async (files) => {
    if (!files || files.length === 0) return

    const { validFiles, errors } = validateFiles(Array.from(files))

    if (errors.length > 0) {
      setError(errors.join('\n'))
      return
    }

    if (validFiles.length === 0) {
      setError('No valid files to upload')
      return
    }

    setStatus('uploading')
    setError(null)
    setProgress(10)

    try {
      // Simulate progress updates
      const progressInterval = setInterval(() => {
        setProgress(prev => Math.min(prev + 20, 90))
      }, 200)

      const result = await uploadDocument(sessionId, documentType, validFiles)

      clearInterval(progressInterval)
      setProgress(100)

      if (result.success) {
        setStatus('uploaded')
        setUploadedFiles(result.files || [])
        if (onUploadComplete) {
          onUploadComplete(documentType, result)
        }
      } else {
        throw new Error(result.message || 'Upload failed')
      }
    } catch (err) {
      console.error('Upload error:', err)
      setStatus('error')
      setError(err.message || 'Failed to upload document')
      setProgress(0)
    }
  }

  const handleFileSelect = (e) => {
    const files = e.target.files
    handleUpload(files)
    // Reset input so same file can be selected again
    e.target.value = ''
  }

  const handleDragOver = useCallback((e) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(true)
  }, [])

  const handleDragLeave = useCallback((e) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(false)
  }, [])

  const handleDrop = useCallback((e) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(false)

    const files = e.dataTransfer.files
    handleUpload(files)
  }, [sessionId, documentType])

  const handleClick = () => {
    if (status !== 'uploading') {
      fileInputRef.current?.click()
    }
  }

  const handleRetry = () => {
    setStatus('pending')
    setError(null)
    setProgress(0)
    fileInputRef.current?.click()
  }

  const renderButton = () => {
    switch (status) {
      case 'uploading':
        return (
          <div className="flex items-center gap-2 px-3 py-1.5 bg-primary-orange/10 text-primary-orange rounded-lg">
            <Loader2 size={16} className="animate-spin" />
            <span className="text-sm font-medium">{progress}%</span>
          </div>
        )

      case 'uploaded':
        return (
          <button
            onClick={handleClick}
            className="flex items-center gap-2 px-3 py-1.5 bg-success/10 text-success rounded-lg hover:bg-success/20 transition-colors"
          >
            <CheckCircle size={16} />
            <span className="text-sm font-medium">Uploaded</span>
          </button>
        )

      case 'error':
        return (
          <button
            onClick={handleRetry}
            className="flex items-center gap-2 px-3 py-1.5 bg-error/10 text-error rounded-lg hover:bg-error/20 transition-colors"
          >
            <AlertCircle size={16} />
            <span className="text-sm font-medium">Retry</span>
          </button>
        )

      default: // pending
        return (
          <button
            onClick={handleClick}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            className={`flex items-center gap-2 px-3 py-1.5 rounded-lg transition-colors ${
              isDragging
                ? 'bg-primary-orange/20 border-2 border-dashed border-primary-orange'
                : 'bg-primary-orange/10 text-primary-orange hover:bg-primary-orange/20'
            }`}
          >
            <Upload size={16} />
            <span className="text-sm font-medium">Upload</span>
          </button>
        )
    }
  }

  return (
    <div className="relative">
      {/* Hidden file input */}
      <input
        ref={fileInputRef}
        type="file"
        accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
        multiple
        onChange={handleFileSelect}
        className="hidden"
      />

      {/* Upload button */}
      {renderButton()}

      {/* Error tooltip */}
      {error && status === 'error' && (
        <div className="absolute right-0 top-full mt-2 z-10 w-64 p-3 bg-white rounded-lg shadow-lg border border-error/20">
          <div className="flex items-start gap-2">
            <AlertCircle size={16} className="text-error flex-shrink-0 mt-0.5" />
            <div className="flex-1">
              <p className="text-sm text-error whitespace-pre-line">{error}</p>
              <button
                onClick={() => setError(null)}
                className="mt-2 text-xs text-text-muted hover:text-text-dark"
              >
                Dismiss
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Uploaded files info */}
      {status === 'uploaded' && uploadedFiles.length > 0 && (
        <div className="absolute right-0 top-full mt-2 z-10 w-64 p-3 bg-white rounded-lg shadow-lg border border-success/20">
          <div className="flex items-center gap-2 mb-2">
            <CheckCircle size={16} className="text-success" />
            <span className="text-sm font-medium text-text-dark">
              {uploadedFiles.length} file(s) uploaded
            </span>
            <button
              onClick={() => setUploadedFiles([])}
              className="ml-auto text-text-muted hover:text-text-dark"
            >
              <X size={14} />
            </button>
          </div>
          <ul className="space-y-1">
            {uploadedFiles.map((file, index) => (
              <li key={index} className="flex items-center gap-2 text-xs text-text-muted">
                <FileText size={12} />
                <span className="truncate">{file.original_name}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

export default DocumentUploadButton
