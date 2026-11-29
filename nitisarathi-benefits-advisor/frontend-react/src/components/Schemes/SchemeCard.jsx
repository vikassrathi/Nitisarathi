import { ArrowRight, IndianRupee } from 'lucide-react'
import StatusBadge from '../Common/StatusBadge'
import { formatRupeesShort } from '../../utils/format'
import { categoryLabel, frequencyLabel, benefitTypeLabel, localized } from '../../utils/i18n'

const categoryColors = {
  agriculture: 'badge-green',
  health: 'badge-blue',
  education: 'badge-orange',
  pension: 'bg-purple-100 text-purple-700',
  women: 'bg-pink-100 text-pink-700',
  housing: 'bg-amber-100 text-amber-700',
  employment: 'bg-cyan-100 text-cyan-700',
  social_security: 'bg-indigo-100 text-indigo-700',
  food: 'bg-lime-100 text-lime-800',
  finance: 'bg-teal-100 text-teal-700'
}

function SchemeCard({ scheme, onClick, language = 'en' }) {
  const { name, name_hi, full_name, category, benefit } = scheme
  const hi = language === 'hi'
  const fullName = hi ? name_hi : full_name
  const description = localized(benefit, 'description', language)
  const ministry = localized(scheme, 'ministry', language)

  const formatAmount = (amount) => (amount ? formatRupeesShort(amount) : null)

  const benefitAmount = formatAmount(benefit?.amount)
  const benefitMax = formatAmount(benefit?.amount_max)

  return (
    <div
      onClick={onClick}
      className="card-hover cursor-pointer group"
    >
      {/* Category Badge */}
      <div className="flex items-start justify-between mb-3">
        <span className={`badge ${categoryColors[category] || 'badge-gray'}`}>
          {categoryLabel(category, language)}
        </span>
        {benefit?.frequency && (
          <span className="text-xs text-text-muted">
            {frequencyLabel(benefit.frequency, language)}
          </span>
        )}
      </div>

      {/* Scheme Name */}
      <h3 className="font-semibold text-text-dark mb-1 group-hover:text-primary-orange transition-colors">
        {fullName || name}
      </h3>
      {fullName && fullName !== name && (
        <p className="text-sm text-text-muted mb-3">{name}</p>
      )}

      {/* Benefit Amount */}
      {(benefitAmount || description) && (
        <div className="flex items-center gap-2 mb-3">
          {benefitAmount && (
            <div className="flex items-center text-primary-orange font-semibold">
              <IndianRupee size={16} />
              <span>
                {benefitAmount}
                {benefitMax && benefitMax !== benefitAmount && ` - ${benefitMax}`}
              </span>
            </div>
          )}
          {benefit?.type && (
            <span className="text-xs text-text-muted">
              ({benefitTypeLabel(benefit.type, language)})
            </span>
          )}
        </div>
      )}

      {/* Description */}
      {description && (
        <p className="text-sm text-text-muted line-clamp-2 mb-3">
          {description}
        </p>
      )}

      {/* Ministry */}
      {ministry && (
        <p className="text-xs text-text-light mb-3">{ministry}</p>
      )}

      {/* View Details */}
      <div className="flex items-center text-primary-orange text-sm font-medium group-hover:gap-2 transition-all">
        <span>{hi ? 'पूरी जानकारी' : 'View details'}</span>
        <ArrowRight size={16} className="ml-1 group-hover:translate-x-1 transition-transform" />
      </div>
    </div>
  )
}

export default SchemeCard
