import { Component } from 'react'
import { AlertTriangle } from 'lucide-react'

/**
 * Keeps one broken page from blanking the whole app.
 * Resets when resetKey changes (e.g. on navigation).
 */
class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { error: null }
  }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    console.error('Page error:', error, info?.componentStack)
  }

  componentDidUpdate(prevProps) {
    if (this.state.error && prevProps.resetKey !== this.props.resetKey) {
      this.setState({ error: null })
    }
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="max-w-md mx-auto mt-16 text-center p-6">
        <AlertTriangle size={32} className="text-warning mx-auto mb-3" />
        <h2 className="text-lg font-semibold text-text-dark mb-1">Something went wrong on this page</h2>
        <p className="text-sm text-text-muted mb-4">Please go back or try again.</p>
        <button onClick={() => this.setState({ error: null })} className="btn-primary">
          Try again
        </button>
      </div>
    )
  }
}

export default ErrorBoundary
