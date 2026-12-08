import { X, MessageCircle, Mic, FileText, Share2, KeyRound, CheckCircle2, Smartphone, ExternalLink } from 'lucide-react'

const SHARE_TEXT =
  'NitiSarathi: find the government schemes your family qualifies for, by voice in Hindi, Marathi or English.'

const steps = [
  { icon: Smartphone, title: 'Open NitiSarathi on Telegram', text: 'No app login or business approval needed. Works on any phone with Telegram, even on slow data.' },
  { icon: Mic, title: 'Tap Start, pick English or Hindi & send voice notes', text: 'Answer follow-up questions by speaking a voice note or typing.' },
  { icon: CheckCircle2, title: 'Get concise results in the same chat', text: 'See how many schemes you qualify for, crisp benefit amounts, official portal links, and voice replies.' },
  { icon: FileText, title: 'Tap Get Forms Ready for downloadable PDFs', text: 'Download pre-filled application forms directly inside Telegram or share with family / CSC operators.' }
]

function WhatsAppModal({ isOpen, onClose, enabled, number, telegramEnabled, telegramBot }) {
  if (!isOpen) return null

  const shareUrl = `https://wa.me/?text=${encodeURIComponent(`${SHARE_TEXT} ${window.location.origin}`)}`
  const tgUrl = telegramBot ? `https://t.me/${telegramBot.replace(/^@/, '')}?start=hi` : null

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
              <h2 id="whatsapp-title" className="text-lg font-semibold text-text-dark">NitiSarathi on Telegram &amp; WhatsApp</h2>
              {(telegramEnabled || enabled) ? (
                <span className="inline-flex items-center gap-1 text-xs font-medium text-success">
                  <CheckCircle2 size={12} /> {telegramEnabled ? 'Telegram Bot Live' : 'Connected'}
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-warning/15 text-amber-700">
                  <KeyRound size={12} /> Bot key not set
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

            {tgUrl && (
              <a
                href={tgUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-4 w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#0088cc] hover:bg-[#0077b3] text-white font-medium py-2.5 transition-colors"
              >
                <ExternalLink size={16} /> Open NitiSarathi on Telegram (@{telegramBot.replace(/^@/, '')})
              </a>
            )}
            {enabled && number && (
              <a
                href={`https://wa.me/${number}?text=${encodeURIComponent('Hi')}`}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-3 w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#25D366] hover:bg-[#1ebe57] text-white font-medium py-2.5 transition-colors"
              >
                <ExternalLink size={16} /> Open NitiSarathi in WhatsApp
              </a>
            )}
            {!tgUrl && !(enabled && number) && (
              <p className="mt-4 text-xs text-text-light">
                Configure <code>TELEGRAM_BOT_TOKEN</code> or Meta WhatsApp keys in <code>.env</code> to enable messaging.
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
