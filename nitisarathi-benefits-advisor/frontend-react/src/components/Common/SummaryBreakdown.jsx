import { IndianRupee, Sparkles, Clock, TrendingUp, Landmark, ShieldCheck } from 'lucide-react'
import { buildBreakdownBullets } from '../../utils/i18n'

const ROW_META = {
  monthly: { Icon: IndianRupee, accent: 'text-success bg-success/10' },
  one_time: { Icon: Sparkles, accent: 'text-primary-orange bg-primary-orange/10' },
  pension: { Icon: Clock, accent: 'text-info bg-info/10' },
  lifetime: { Icon: TrendingUp, accent: 'text-primary-orange bg-primary-orange/10' },
  loans: { Icon: Landmark, accent: 'text-info bg-info/10' },
  cover: { Icon: ShieldCheck, accent: 'text-success bg-success/10' },
}

export default function SummaryBreakdown({ breakdown, schemes = [], language = 'en', compact = false, onSelectScheme = null }) {
  const bullets = buildBreakdownBullets(breakdown, schemes, language)
  if (!bullets.length) return null
  const clickHint = language === 'hi' ? 'योजना की पूरी जानकारी देखने के लिए क्लिक करें' : 'Click to read full scheme details'

  return (
    <ul className={`grid ${compact ? 'gap-2' : 'sm:grid-cols-2 gap-3'}`}>
      {bullets.map((b) => {
        const meta = ROW_META[b.key] || ROW_META.monthly
        const Icon = meta.Icon
        return (
          <li
            key={b.key}
            className="rounded-xl bg-white border border-border-light px-3.5 py-2.5 text-left shadow-[0_1px_2px_rgba(0,0,0,0.03)]"
          >
            <div className="flex items-start gap-2.5">
              <span className={`mt-0.5 w-7 h-7 rounded-lg flex items-center justify-center shrink-0 ${meta.accent}`}>
                <Icon size={15} />
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-0.5">
                  <span className="text-xs font-medium text-text-muted">• {b.label}</span>
                  <span className="text-sm sm:text-base font-bold text-text-dark">{b.value}</span>
                </div>
                {Array.isArray(b.chips) && b.chips.length > 0 && (
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {b.chips.map((ch) =>
                      onSelectScheme ? (
                        <button
                          key={ch.id}
                          type="button"
                          onClick={() => onSelectScheme(ch.id, b.key)}
                          title={ch.id === 'more' ? undefined : clickHint}
                          className="inline-flex items-center gap-1 rounded-full bg-bg-cream border border-border-light px-2 py-0.5 text-[11px] font-medium text-text-dark hover:border-primary-orange hover:bg-primary-orange/10 hover:text-primary-orange cursor-pointer transition-colors"
                        >
                          <span>{ch.name}</span>
                          {ch.amtText && <span className="text-primary-orange font-semibold">{ch.amtText}</span>}
                        </button>
                      ) : (
                        <span
                          key={ch.id}
                          className="inline-flex items-center gap-1 rounded-full bg-bg-cream border border-border-light px-2 py-0.5 text-[11px] font-medium text-text-dark"
                        >
                          <span>{ch.name}</span>
                          {ch.amtText && <span className="text-primary-orange font-semibold">{ch.amtText}</span>}
                        </span>
                      )
                    )}
                  </div>
                )}
              </div>
            </div>
          </li>
        )
      })}
    </ul>
  )
}
