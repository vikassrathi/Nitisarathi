import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { Plus, ChevronLeft, ChevronRight, MessageCircle, X, History } from 'lucide-react'
import { navItems } from './Navbar'
import { getRecentChecks } from '../../utils/recentChecks'

const L = {
  en: { newCheck: 'New check', recent: 'Recent checks', empty: 'Your completed checks will appear here.', schemes: 'schemes',
    whatsapp: 'Telegram & WhatsApp', waOn: 'Send a voice note to start', waOff: 'Try it here · key not set',
    telegramReady: 'Open bot on Telegram',
    offline: 'Backend offline', aiOn: 'Online · AI on · voice', demo: 'Online · offline demo (no AI key)',
    now: 'just now', min: 'min ago', h: 'h ago' },
  hi: { newCheck: 'नई जाँच', recent: 'हाल की जाँचें', empty: 'पूरी की गई जाँचें यहाँ दिखेंगी।', schemes: 'योजनाएँ',
    whatsapp: 'Telegram और WhatsApp', waOn: 'शुरू करने के लिए वॉइस नोट भेजें', waOff: 'यहीं आज़माएँ · कुंजी नहीं',
    telegramReady: 'Telegram पर बॉट खोलें',
    offline: 'सर्वर बंद है', aiOn: 'ऑनलाइन · AI चालू · आवाज़', demo: 'ऑनलाइन · ऑफ़लाइन डेमो (AI कुंजी नहीं)',
    now: 'अभी', min: 'मिनट पहले', h: 'घंटे पहले' }
}

const isMobile = () => typeof window !== 'undefined' && window.innerWidth < 1024

function timeAgo(iso, l) {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000)
  if (minutes < 1) return l.now
  if (minutes < 60) return `${minutes} ${l.min}`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} ${l.h}`
  return new Date(iso).toLocaleDateString()
}

function Sidebar({ isOpen, onToggle, onClose, onNewChat, onOpenCheck, onWhatsAppClick, appStatus, language = 'en' }) {
  const l = L[language] || L.en
  const [recent, setRecent] = useState(getRecentChecks)

  useEffect(() => {
    const refresh = () => setRecent(getRecentChecks())
    window.addEventListener('ns-recent-checks', refresh)
    return () => window.removeEventListener('ns-recent-checks', refresh)
  }, [])

  if (!isOpen) {
    return (
      <button
        onClick={onToggle}
        className="hidden lg:flex fixed left-0 top-1/2 -translate-y-1/2 bg-white border border-l-0 border-border-light p-1.5 rounded-r-lg z-40 hover:bg-gray-50"
        aria-label="Open sidebar"
      >
        <ChevronRight size={16} className="text-text-muted" />
      </button>
    )
  }

  const closeOnMobile = () => {
    if (isMobile()) onClose()
  }
  const backendOnline = appStatus && appStatus.status !== 'offline'

  return (
    <>
      {/* Backdrop on phones/tablets */}
      <div className="lg:hidden fixed inset-0 top-16 bg-black/30 z-30" onClick={onClose} />

      <aside className="w-72 lg:w-60 bg-white border-r border-border-light h-[calc(100vh-4rem)] fixed left-0 top-16 z-40 flex flex-col">
        <div className="flex items-center gap-2 p-3">
          <button
            onClick={onNewChat}
            className="flex-1 flex items-center justify-center gap-2 rounded-lg bg-primary-orange text-white py-2.5 text-sm font-medium hover:bg-primary-orange-dark transition-colors"
          >
            <Plus size={16} /> {l.newCheck}
          </button>
          <button
            onClick={onToggle}
            className="p-2 rounded-lg text-text-muted hover:bg-gray-100"
            aria-label="Close sidebar"
          >
            <ChevronLeft size={16} className="hidden lg:block" />
            <X size={16} className="lg:hidden" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-3 pb-3">
          {/* Mobile navigation */}
          <nav className="md:hidden mb-4 space-y-0.5">
            {navItems.map(({ label, path, icon: Icon }) => (
              <Link
                key={path}
                to={path}
                onClick={closeOnMobile}
                className="flex items-center gap-3 px-2 py-2 rounded-lg text-sm text-text-dark hover:bg-gray-50"
              >
                <Icon size={16} className="text-text-muted" />
                {label[language] || label.en}
              </Link>
            ))}
          </nav>

          {/* Recent checks (this browser only) */}
          <p className="px-2 mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-text-light">{l.recent}</p>
          {recent.length === 0 ? (
            <p className="px-2 py-2 text-xs text-text-light">{l.empty}</p>
          ) : (
            <ul className="space-y-0.5">
              {recent.map((check) => (
                <li key={check.id}>
                  <button
                    onClick={() => onOpenCheck(check.id)}
                    className="w-full flex items-start gap-2.5 px-2 py-2 rounded-lg text-left hover:bg-gray-50"
                  >
                    <History size={14} className="mt-0.5 text-text-light shrink-0" />
                    <span className="min-w-0">
                      <span className="block text-sm text-text-dark truncate">{check.title}</span>
                      <span className="block text-[11px] text-text-light">
                        {check.schemes} {l.schemes} · {timeAgo(check.at, l)}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* WhatsApp + status */}
        <div className="border-t border-border-light p-3 space-y-3">
          <button
            onClick={() => {
              closeOnMobile()
              onWhatsAppClick()
            }}
            className="w-full flex items-center gap-2.5 rounded-lg px-2 py-2 text-left hover:bg-[#25D366]/10 transition-colors"
          >
            <span className="w-8 h-8 rounded-full bg-[#25D366] flex items-center justify-center shrink-0">
              <MessageCircle size={16} className="text-white" />
            </span>
            <span>
              <span className="block text-sm font-medium text-text-dark">{l.whatsapp}</span>
              <span className="block text-[11px] text-text-muted">
                {appStatus?.telegram_enabled ? l.telegramReady : appStatus?.whatsapp_enabled ? l.waOn : l.waOff}
              </span>
            </span>
          </button>
          <div className="flex items-center gap-2 px-2">
            <span className={`w-1.5 h-1.5 rounded-full ${backendOnline ? 'bg-success' : 'bg-error'}`} />
            <span className="text-[11px] text-text-light">
              {!backendOnline
                ? l.offline
                : appStatus?.llm_enabled
                  ? `${l.aiOn}: ${appStatus?.speech_provider === 'azure' ? 'Azure' : 'local'}`
                  : l.demo}
            </span>
          </div>
        </div>
      </aside>
    </>
  )
}

export default Sidebar
