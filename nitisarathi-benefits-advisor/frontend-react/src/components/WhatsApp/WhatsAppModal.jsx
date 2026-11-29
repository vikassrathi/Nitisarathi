import { X, MessageCircle, Mic, FileText, Share2, KeyRound, CheckCircle2, Smartphone, ExternalLink } from 'lucide-react'

const SHARE_TEXT =
  'NitiSarathi: find the government schemes your family qualifies for, by voice in Hindi, Marathi or English.'

const steps = [
  { icon: Smartphone, title: 'Message the NitiSarathi number', text: 'No app to install. Works on any phone with WhatsApp, even on slow data.' },
  { icon: Mic, title: 'Send a voice note in your language', text: 'Speak in Hindi, Marathi or English. Answer a few questions by voice or tap a button.' },
  { icon: CheckCircle2, title: 'Get your schemes in the same chat', text: 'Eligible schemes, money you can get, and where to apply. Tap buttons instead of typing. (Spoken replies: coming next.)' },
  { icon: FileText, title: 'Get your document checklist', text: 'Forward it to family or show it at the CSC / Gram Panchayat office. (Pre-filled PDF forms: coming next.)' }
]

function WhatsAppModal({ isOpen, onClose, enabled, number }) {
  if (!isOpen) return null

  const shareUrl = `https://wa.me/?text=${encodeURIComponent(`${SHARE_TEXT} ${window.location.origin}`)}`

  return (
    <div className="fixed inset-0 z-[60] flex items-end sm:items-center justify-center bg-black/40 p-0 sm:p-4" onClick={onClose}>
      <div
        className="bg-white w-full sm:max-w-4xl max-h-[94vh] overflow-y-auto rounded-t-2xl sm:rounded-2xl shadow-xl"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="whatsapp-title"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 p-5 border-b border-border-light">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-full bg-[#25D366] flex items-center justify-center">
              <MessageCircle size={22} className="text-white" />
            </div>
            <div>
              <h2 id="whatsapp-title" className="text-lg font-semibold text-text-dark">NitiSarathi on WhatsApp</h2>
              {enabled ? (
                <span className="inline-flex items-center gap-1 text-xs font-medium text-success">
                  <CheckCircle2 size={12} /> Connected
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-warning/15 text-amber-700">
                  <KeyRound size={12} /> WhatsApp key not set
                </span>
              )}
            </div>
          </div>
          <button onClick={onClose} className="p-2 rounded-lg hover:bg-gray-100" aria-label="Close">
            <X size={18} className="text-text-muted" />
          </button>
        </div>

        <div className="grid md:grid-cols-2 gap-6 p-5">
          {/* How it works */}
          <div>
            <h3 className="text-sm font-semibold text-text-dark mb-3">How it works on WhatsApp</h3>
            <ol className="space-y-4">
              {steps.map(({ icon: Icon, title, text }, i) => (
                <li key={title} className="flex gap-3">
                  <div className="w-8 h-8 shrink-0 rounded-full bg-[#25D366]/15 text-[#128C7E] flex items-center justify-center text-sm font-semibold">
                    {i + 1}
                  </div>
                  <div>
                    <p className="text-sm font-medium text-text-dark flex items-center gap-1.5">
                      <Icon size={14} className="text-[#128C7E]" /> {title}
                    </p>
                    <p className="text-sm text-text-muted">{text}</p>
                  </div>
                </li>
              ))}
            </ol>

            <div className="mt-5 rounded-xl bg-bg-cream p-4 text-sm text-text-muted">
              <p className="font-medium text-text-dark mb-1">Why WhatsApp?</p>
              Rural families already send voice notes every day. Meeting them there means no new app,
              no typing, and results they can forward to family or a CSC operator.
            </div>

            {enabled && number ? (
              <a
                href={`https://wa.me/${number}?text=${encodeURIComponent('Hi')}`}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-4 w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#25D366] hover:bg-[#1ebe57] text-white font-medium py-2.5 transition-colors"
              >
                <ExternalLink size={16} /> Open NitiSarathi in WhatsApp
              </a>
            ) : (
              <p className="mt-4 text-xs text-text-light">
                The live bot needs Meta WhatsApp Cloud API keys (<code>WHATSAPP_ACCESS_TOKEN</code>,{' '}
                <code>WHATSAPP_PHONE_NUMBER_ID</code>, see <code>.env.example</code>). The home-screen chat runs the
                same bot without any keys.
              </p>
            )}
          </div>

          {/* Real WhatsApp + sharing */}
          <div className="flex flex-col">
            <div className="rounded-xl border border-border-light p-4 mb-4">
              <p className="text-sm font-semibold text-text-dark mb-1">Same assistant, two ways in</p>
              <p className="text-sm text-text-muted">
                The voice assistant on this website and the WhatsApp bot share the same brain: same questions,
                same Azure voice, same filled forms. On WhatsApp you just send voice notes.
              </p>
            </div>

            <a
              href={shareUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-4 w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#25D366] hover:bg-[#1ebe57] text-white font-medium py-2.5 transition-colors"
            >
              <Share2 size={16} /> Share NitiSarathi on WhatsApp
            </a>
            <p className="mt-2 text-xs text-text-light text-center">Sharing works now; no key needed.</p>
          </div>
        </div>
      </div>
    </div>
  )
}

export default WhatsAppModal
