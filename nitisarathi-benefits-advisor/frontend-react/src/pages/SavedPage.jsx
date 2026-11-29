import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bookmark, Clock, FileText, Download } from 'lucide-react'
import { getRecentChecks } from '../utils/recentChecks'

function SavedPage() {
  const [savedSchemes] = useState([])
  const [recentSessions, setRecentSessions] = useState([])
  const navigate = useNavigate()

  // Recent checks are kept only in this browser, never listed from the server
  useEffect(() => {
    setRecentSessions(
      getRecentChecks().map((c) => ({
        session_id: c.id,
        title: c.title,
        updated_at: new Date(c.at).toLocaleString(),
        eligible_count: c.schemes
      }))
    )
  }, [])

  return (
    <div className="p-4 sm:p-6">
      <div className="max-w-4xl mx-auto">
        <h1 className="text-2xl font-bold text-text-dark mb-2">Saved Items</h1>
        <p className="text-text-muted mb-8">
          Your saved schemes and recent eligibility checks
        </p>

        {/* Recent Sessions */}
        <section className="mb-8">
          <h2 className="text-lg font-semibold text-text-dark mb-4 flex items-center gap-2">
            <Clock size={20} className="text-primary-orange" />
            Recent Sessions
          </h2>

          {recentSessions.length === 0 ? (
            <div className="bg-white rounded-xl shadow-card p-8 text-center">
              <Clock size={48} className="mx-auto text-text-light mb-4" />
              <p className="text-text-muted mb-4">
                No recent eligibility checks
              </p>
              <p className="text-sm text-text-light">
                Start a chat to check your eligibility for government schemes
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {recentSessions.map((session) => (
                <div
                  key={session.session_id}
                  className="bg-white rounded-xl shadow-card p-4 flex items-center justify-between"
                >
                  <div className="flex items-center gap-4">
                    <div className="w-10 h-10 bg-bg-cream rounded-full flex items-center justify-center">
                      <FileText size={20} className="text-primary-orange" />
                    </div>
                    <div>
                      <p className="font-medium text-text-dark">{session.title}</p>
                      <p className="text-sm text-text-muted">{session.updated_at}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="badge-green">{session.eligible_count || 0} eligible</span>
                    <button
                      className="btn-ghost p-2"
                      onClick={() => navigate(`/?session_id=${session.session_id}`)}
                      title="Open report"
                    >
                      <Download size={18} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Saved Schemes */}
        <section>
          <h2 className="text-lg font-semibold text-text-dark mb-4 flex items-center gap-2">
            <Bookmark size={20} className="text-primary-orange" />
            Saved Schemes
          </h2>

          {savedSchemes.length === 0 ? (
            <div className="bg-white rounded-xl shadow-card p-8 text-center">
              <Bookmark size={48} className="mx-auto text-text-light mb-4" />
              <p className="text-text-muted mb-4">
                No saved schemes yet
              </p>
              <p className="text-sm text-text-light">
                Browse schemes and save ones you're interested in
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {savedSchemes.map((scheme) => (
                <div
                  key={scheme.id}
                  className="bg-white rounded-xl shadow-card p-4"
                >
                  <div className="flex items-start justify-between mb-2">
                    <span className="badge-orange">{scheme.category}</span>
                    <button className="text-primary-orange">
                      <Bookmark size={18} fill="currentColor" />
                    </button>
                  </div>
                  <h3 className="font-semibold text-text-dark mb-1">{scheme.name}</h3>
                  <p className="text-sm text-text-muted">{scheme.benefit}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}

export default SavedPage
