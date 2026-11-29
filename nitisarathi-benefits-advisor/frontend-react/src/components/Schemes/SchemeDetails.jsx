import { useState, useEffect } from 'react'
import { ArrowLeft, IndianRupee, Check, X, ExternalLink, FileText, Building2 } from 'lucide-react'
import { getScheme } from '../../services/api'
import { formatExclusion } from '../../utils/format'
import { categoryLabel, frequencyLabel, benefitTypeLabel, localized } from '../../utils/i18n'

const T = {
  en: { back: 'Back to schemes', failed: 'Could not load this scheme', goBack: 'Go back', eligibility: 'Who can apply',
    required: 'Conditions', exclusions: 'Not for', documents: 'Documents needed', mandatory: 'Required', howTo: 'How to apply',
    online: 'Apply online', offline: 'At the office', check: 'Check my eligibility', official: 'Official website',
    central: 'Central government', state: 'State government' },
  hi: { back: 'योजनाओं की सूची पर लौटें', failed: 'योजना की जानकारी नहीं मिली', goBack: 'वापस जाएँ', eligibility: 'कौन आवेदन कर सकता है',
    required: 'शर्तें', exclusions: 'किनके लिए नहीं', documents: 'ज़रूरी दस्तावेज़', mandatory: 'ज़रूरी', howTo: 'आवेदन कैसे करें',
    online: 'ऑनलाइन आवेदन', offline: 'दफ़्तर में', check: 'मेरी पात्रता जाँचें', official: 'आधिकारिक वेबसाइट',
    central: 'केंद्र सरकार', state: 'राज्य सरकार' }
}

const categoryColors = {
  agriculture: 'badge-green',
  health: 'badge-blue',
  education: 'badge-orange',
  pension: 'bg-purple-100 text-purple-700',
  women: 'bg-pink-100 text-pink-700',
  housing: 'bg-amber-100 text-amber-700',
  employment: 'bg-cyan-100 text-cyan-700'
}

function SchemeDetails({ schemeId, onBack, onCheckEligibility, language = 'en' }) {
  const t = T[language] || T.en
  const [scheme, setScheme] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    loadScheme()
  }, [schemeId])

  const loadScheme = async () => {
    try {
      setLoading(true)
      const data = await getScheme(schemeId)
      setScheme(data)
    } catch (err) {
      setError(t.failed)
      console.error(err)
    } finally {
      setLoading(false)
    }
  }

  if (loading) {
    return (
      <div className="animate-pulse">
        <div className="h-8 bg-gray-200 rounded w-48 mb-4" />
        <div className="h-6 bg-gray-200 rounded w-32 mb-6" />
        <div className="h-4 bg-gray-200 rounded w-full mb-2" />
        <div className="h-4 bg-gray-200 rounded w-3/4 mb-6" />
        <div className="grid grid-cols-2 gap-4">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="h-24 bg-gray-200 rounded" />
          ))}
        </div>
      </div>
    )
  }

  if (error || !scheme) {
    return (
      <div className="text-center py-12">
        <p className="text-error mb-4">{error || t.failed}</p>
        <button onClick={onBack} className="btn-secondary">
          {t.goBack}
        </button>
      </div>
    )
  }

  const { name, name_hi, full_name, category, level, benefit, eligibility, documents_required, application, source_url } = scheme
  const hi = language === 'hi'
  const fullName = hi ? name_hi : full_name
  const ministry = localized(scheme, 'ministry', language)
  const conditions = (hi ? scheme.conditions_hi : scheme.conditions) || []
  const exclusions = (hi ? scheme.exclusions_hi : scheme.exclusions) || []

  return (
    <div className="max-w-4xl mx-auto">
      {/* Back Button */}
      <button
        onClick={onBack}
        className="flex items-center gap-2 text-text-muted hover:text-text-dark mb-4 transition-colors"
      >
        <ArrowLeft size={18} />
        <span>{t.back}</span>
      </button>

      {/* Header */}
      <div className="bg-white rounded-xl shadow-card p-6 mb-6">
        <div className="flex flex-wrap items-start gap-2 mb-4">
          <span className={`badge ${categoryColors[category] || 'badge-gray'}`}>
            {categoryLabel(category, language)}
          </span>
          <span className="badge-gray">{level === 'central' ? t.central : level === 'state' ? t.state : level}</span>
        </div>

        <h1 className="text-2xl font-bold text-text-dark mb-1">{fullName || name}</h1>
        {fullName && fullName !== name && <p className="text-lg text-text-muted mb-4">{name}</p>}

        {ministry && (
          <div className="flex items-center gap-2 text-sm text-text-muted mb-4">
            <Building2 size={16} />
            <span>{ministry}</span>
          </div>
        )}

        {/* Benefit Amount */}
        {benefit && (
          <div className="bg-bg-cream rounded-xl p-4">
            <div className="flex items-center gap-3">
              <div className="w-12 h-12 bg-primary-orange/10 rounded-full flex items-center justify-center">
                <IndianRupee size={24} className="text-primary-orange" />
              </div>
              <div>
                <div className="text-2xl font-bold text-primary-orange">
                  {benefit.amount?.toLocaleString('en-IN')}
                  {benefit.amount_max && benefit.amount_max !== benefit.amount && (
                    <span> - {benefit.amount_max.toLocaleString('en-IN')}</span>
                  )}
                </div>
                <div className="text-sm text-text-muted">
                  {[benefitTypeLabel(benefit.type, language), frequencyLabel(benefit.frequency, language)].filter(Boolean).join(' · ')}
                </div>
              </div>
            </div>
            {localized(benefit, 'description', language) && (
              <p className="mt-3 text-text-dark">{localized(benefit, 'description', language)}</p>
            )}
          </div>
        )}
      </div>

      {/* Eligibility */}
      <div className="bg-white rounded-xl shadow-card p-6 mb-6">
        <h2 className="text-lg font-semibold text-text-dark mb-4 flex items-center gap-2">
          <Check size={20} className="text-success" />
          {t.eligibility}
        </h2>

        {(conditions.length > 0 || eligibility?.hard_rules?.length > 0) && (
          <div className="mb-4">
            <h3 className="text-sm font-medium text-text-muted mb-2">{t.required}</h3>
            <ul className="space-y-2">
              {(conditions.length ? conditions : eligibility.hard_rules.map(formatRule)).map((text, index) => (
                <li key={index} className="flex items-start gap-2 text-text-dark">
                  <Check size={16} className="text-success mt-1 flex-shrink-0" />
                  <span>{text}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {(exclusions.length > 0 || eligibility?.exclusions?.length > 0) && (
          <div>
            <h3 className="text-sm font-medium text-text-muted mb-2">{t.exclusions}</h3>
            <ul className="space-y-2">
              {(exclusions.length ? exclusions : eligibility.exclusions.map(formatExclusion)).map((text, index) => (
                <li key={index} className="flex items-start gap-2 text-text-dark">
                  <X size={16} className="text-error mt-1 flex-shrink-0" />
                  <span>{text}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* Documents */}
      {documents_required && documents_required.length > 0 && (
        <div className="bg-white rounded-xl shadow-card p-6 mb-6">
          <h2 className="text-lg font-semibold text-text-dark mb-4 flex items-center gap-2">
            <FileText size={20} className="text-info" />
            {t.documents}
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {documents_required.map((doc, index) => (
              <div
                key={index}
                className={`flex items-start gap-2 p-3 rounded-lg ${
                  doc.mandatory ? 'bg-error/5' : 'bg-gray-50'
                }`}
              >
                <FileText size={16} className={doc.mandatory ? 'text-error' : 'text-text-muted'} />
                <div>
                  <span className="text-text-dark">{localized(doc, 'description', language) || doc.doc_type}</span>
                  {doc.mandatory && (
                    <span className="ml-2 text-xs text-error">*{t.mandatory}</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* How to Apply */}
      {application && (
        <div className="bg-white rounded-xl shadow-card p-6 mb-6">
          <h2 className="text-lg font-semibold text-text-dark mb-4">{t.howTo}</h2>

          {localized(application, 'process', language) && (
            <p className="text-text-dark mb-4">{localized(application, 'process', language)}</p>
          )}

          <div className="flex flex-wrap gap-3">
            {application.portal && (
              <a
                href={application.portal}
                target="_blank"
                rel="noopener noreferrer"
                className="btn-primary flex items-center gap-2"
              >
                <ExternalLink size={16} />
                {t.online}
              </a>
            )}
            {application.offline_office && (
              <div className="flex items-center gap-2 text-text-muted">
                <Building2 size={16} />
                <span>{t.offline}: {localized(application, 'offline_office', language)}</span>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Actions */}
      <div className="flex flex-wrap gap-4">
        <button
          onClick={() => onCheckEligibility(schemeId, fullName || name)}
          className="btn-primary flex-1 sm:flex-none"
        >
          {t.check}
        </button>
        {source_url && (
          <a
            href={source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="btn-secondary flex items-center gap-2"
          >
            <ExternalLink size={16} />
            {t.official}
          </a>
        )}
      </div>
    </div>
  )
}

function formatRule(rule) {
  // OR group, e.g. Stand-Up India: SC/ST household OR woman applicant
  if (Array.isArray(rule?.rules)) {
    return rule.rules.map(formatRule).join('  OR  ')
  }
  const { field = '', operator, value } = rule || {}
  const fieldName = String(field)
    .replace(/^(member|household|location)\./, '')
    .replace(/[._]/g, ' ')

  let operatorText = ''
  switch (operator) {
    case '==': operatorText = 'is'; break
    case '!=': operatorText = 'is not'; break
    case '>': operatorText = 'greater than'; break
    case '>=': operatorText = 'at least'; break
    case '<': operatorText = 'less than'; break
    case '<=': operatorText = 'at most'; break
    case 'in': operatorText = 'is one of'; break
    case 'contains': operatorText = 'includes'; break
    default: operatorText = operator
  }

  const valueText = Array.isArray(value) ? value.join(', ') : value

  return `${fieldName} ${operatorText} ${valueText}`
}

export default SchemeDetails
