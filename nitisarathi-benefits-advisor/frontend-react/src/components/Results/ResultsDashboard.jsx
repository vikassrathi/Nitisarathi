import { useState, useRef } from 'react'
import { IndianRupee, FileText, RefreshCw, ChevronDown, ChevronUp, AlertTriangle, CheckCircle, Clock, FileCheck, MessageCircle, ShieldCheck, Landmark, ExternalLink } from 'lucide-react'
import { formatRupees, formatRupeesShort } from '../../utils/format'
import { speak } from '../../services/speechService'
import StatusBadge from '../Common/StatusBadge'
import SummaryBreakdown from '../Common/SummaryBreakdown'
import { schemeTitle, schemeFullName, categoryLabel, frequencyLabel, benefitTypeLabel, localized, buildBreakdownBullets } from '../../utils/i18n'

const T = {
  en: {
    title: 'Your eligibility results', subtitle: 'Based on what you told us',
    directTotal: 'Direct grants & cash',
    monthlyLabel: 'Monthly',
    recurring: 'Yearly',
    oneTime: 'One-time subsidies',
    perMo: '/mo',
    perYr: '/yr',
    cover: 'Insurance cover', loans: 'Loans up to', futurePension: 'Pension (60+)',
    lifetimeTitle: 'Est. lifetime benefit', lifetimeNote: 'One-time + recurring + 20-yr pension',
    overallPkg: 'Total eligible package',
    eligible: 'Eligible schemes', docsNeeded: 'Documents',
    summaryLine: ({ n, monthly, recurring, oneTime, pensionMo, lifetime, loans, cover }) => {
      const bits = []
      if (recurring > 0) bits.push(`₹${monthly}/month (₹${recurring}/year)`)
      if (oneTime > 0) bits.push(`₹${oneTime} in one-time subsidies & grants`)
      if (pensionMo > 0) bits.push(`₹${pensionMo}/month pension after 60`)
      if (loans > 0) bits.push(`loans up to ₹${loans}`)
      if (cover > 0) bits.push(`₹${cover} insurance cover`)
      const details = bits.length ? ` — ${bits.join(', ')}` : ''
      const lifeText = lifetime > 0 ? ` Estimated lifetime direct benefit: ₹${lifetime}.` : ''
      return `You are eligible for ${n} schemes${details}.${lifeText}`
    },
    filterAll: 'All', filterRecurring: 'Recurring / Cash', filterOneTime: 'One-time Grants & Subsidies',
    filterLoans: 'Loans & Credit', filterCover: 'Insurance / Pension / Reg.',
    share: 'Share on WhatsApp', readAloud: 'Read aloud', startOver: 'Start over',
    tabs: { schemes: 'Schemes', documents: 'Documents', roadmap: 'Steps', family: 'Family' },
    eligibleBadge: 'Eligible', applicant: 'For', category: 'Category', ministry: 'Ministry / Dept.', whatYouGet: 'Benefit details', officialSource: 'Official details', whereApply: 'Where to apply', applyOnline: 'Apply online',
    why: 'Why you qualify', whyLead: 'You qualify because:', requiredDocs: 'Documents needed',
    conditionsTitle: 'Important conditions & approval steps', conditionsBadge: 'Conditions apply',
    nearTitle: 'You can become eligible for more schemes', nearNone: 'No other scheme is within reach right now. If your situation changes (land, income, a new family member), check again.',
    nearCols: ['Scheme', 'What to do', 'Where'], alternates: 'More schemes to explore',
    docsTitle: 'Documents checklist', docsNote: 'Keep these ready (original and one photocopy each).',
    required: 'Required', recommended: 'Recommended', have: 'You have it', requiredFor: 'Needed for', getAt: 'Get it at',
    roadmapTitle: 'Step-by-step plan', days: 'days', done: 'Done', pending: 'To do',
    familyTitle: 'Family', yrs: 'yrs', summary: 'Summary', head: 'Head of family',
    officeDefault: 'Nearest CSC / Gram Panchayat office', portal: 'Open portal',
    rel: { self: 'Self', spouse: 'Spouse', child: 'Child', parent: 'Parent', sibling: 'Sibling', grandparent: 'Grandparent', grandchild: 'Grandchild', in_law: 'In-law', other: 'Other' },
    gender: { male: 'Male', female: 'Female' }
  },
  hi: {
    title: 'आपकी पात्रता का नतीजा', subtitle: 'आपकी बताई जानकारी के आधार पर',
    directTotal: 'सीधा नकद व अनुदान',
    monthlyLabel: 'मासिक',
    recurring: 'सालाना',
    oneTime: 'एकमुश्त सब्सिडी/अनुदान',
    perMo: '/माह',
    perYr: '/साल',
    cover: 'बीमा कवर', loans: 'लोन पात्रता (तक)', futurePension: 'पेंशन (60+)',
    lifetimeTitle: 'अनुमानित आजीवन लाभ', lifetimeNote: 'एकमुश्त + सालाना + 20-साल पेंशन',
    overallPkg: 'कुल पात्र सहायता',
    eligible: 'पात्र योजनाएँ', docsNeeded: 'दस्तावेज़',
    summaryLine: ({ n, monthly, recurring, oneTime, pensionMo, lifetime, loans, cover }) => {
      const bits = []
      if (recurring > 0) bits.push(`₹${monthly}/माह (₹${recurring}/साल)`)
      if (oneTime > 0) bits.push(`₹${oneTime} एकमुश्त सब्सिडी/अनुदान`)
      if (pensionMo > 0) bits.push(`60+ पर ₹${pensionMo}/माह पेंशन`)
      if (loans > 0) bits.push(`₹${loans} तक लोन`)
      if (cover > 0) bits.push(`₹${cover} बीमा कवर`)
      const details = bits.length ? ` — ${bits.join(', ')}` : ''
      const lifeText = lifetime > 0 ? ` अनुमानित आजीवन सीधा लाभ: ₹${lifetime}।` : ''
      return `आप ${n} योजनाओं के लिए पात्र हैं${details}।${lifeText}`
    },
    filterAll: 'सभी', filterRecurring: 'सालाना / नकद', filterOneTime: 'एकमुश्त अनुदान / सब्सिडी',
    filterLoans: 'लोन / ऋण', filterCover: 'बीमा / पेंशन / रजिस्ट्रेशन',
    share: 'WhatsApp पर भेजें', readAloud: 'सुनिए', startOver: 'नई जाँच',
    tabs: { schemes: 'योजनाएँ', documents: 'दस्तावेज़', roadmap: 'आगे के कदम', family: 'परिवार' },
    eligibleBadge: 'पात्र', applicant: 'किसके लिए', category: 'श्रेणी', ministry: 'मंत्रालय / विभाग', whatYouGet: 'योजना से मिलने वाला लाभ', officialSource: 'आधिकारिक जानकारी', whereApply: 'कहाँ आवेदन करें', applyOnline: 'ऑनलाइन आवेदन',
    why: 'आप पात्र क्यों हैं', whyLead: 'इन कारणों से आप इस योजना के लिए पात्र हैं:', requiredDocs: 'ज़रूरी दस्तावेज़',
    conditionsTitle: 'ज़रूरी शर्तें और मंज़ूरी की प्रक्रिया', conditionsBadge: 'शर्तें लागू',
    nearTitle: 'इन योजनाओं के लिए भी पात्र बन सकते हैं', nearNone: 'अभी कोई और योजना पास में नहीं है। अगर हालात बदलें (ज़मीन, आय, परिवार में नया सदस्य), तो फिर से जाँच करें।',
    nearCols: ['योजना', 'क्या करें', 'कहाँ'], alternates: 'और योजनाएँ देखें',
    docsTitle: 'दस्तावेज़ों की सूची', docsNote: 'ये दस्तावेज़ तैयार रखें (असली और एक-एक फ़ोटोकॉपी)।',
    required: 'ज़रूरी', recommended: 'हो तो अच्छा', have: 'आपके पास है', requiredFor: 'इनके लिए', getAt: 'कहाँ से बनवाएँ',
    roadmapTitle: 'कदम-दर-कदम योजना', days: 'दिन', done: 'हो गया', pending: 'बाकी',
    familyTitle: 'परिवार', yrs: 'साल', summary: 'सारांश', head: 'परिवार के मुखिया',
    officeDefault: 'नज़दीकी CSC / ग्राम पंचायत कार्यालय', portal: 'पोर्टल खोलें',
    rel: { self: 'स्वयं', spouse: 'पति/पत्नी', child: 'संतान', parent: 'माता/पिता', sibling: 'भाई/बहन', grandparent: 'दादा-दादी', grandchild: 'पोता-पोती', in_law: 'बहू/दामाद', other: 'अन्य' },
    gender: { male: 'पुरुष', female: 'महिला' }
  }
}

const INSURANCE = new Set(['insurance'])

function ResultsDashboard({ results, onStartOver, language = 'en' }) {
  const t = T[language] || T.en
  const [expanded, setExpanded] = useState(null)
  const [tab, setTab] = useState('schemes')
  const [schemeGroup, setSchemeGroup] = useState('all')
  const schemesSectionRef = useRef(null)

  const jumpToScheme = (schemeId, bulletKey) => {
    setTab('schemes')
    if (schemeId && schemeId !== 'more') {
      setSchemeGroup('all')
      setExpanded(schemeId)
      setTimeout(() => {
        const el = document.getElementById(`scheme-card-${schemeId}`)
        if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }, 60)
    } else {
      const groupMap = { monthly: 'recurring', one_time: 'one_time', loans: 'loans', cover: 'cover', pension: 'cover', lifetime: 'all' }
      setSchemeGroup(groupMap[bulletKey] || 'all')
      setTimeout(() => {
        schemesSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
      }, 60)
    }
  }

  if (!results) return null

  const schemes = results.final_schemes || []
  const nearMiss = (results.near_miss_schemes || []).filter((s) => s?.scheme_name)
  const alternates = (results.alternate_schemes || []).filter((s) => s?.scheme_name)
  const totalBenefit = Number(results.total_benefit) || 0
  const documents = results.documents_required || []
  const steps = results.roadmap_steps || []
  const breakdown = results.benefit_breakdown || {}
  const monthlyCash = breakdown.monthly_cash !== undefined ? Number(breakdown.monthly_cash) : Math.round((Number(breakdown.annual_cash) || 0) / 12)
  const recurringCash = Number(breakdown.annual_cash) || 0
  const oneTimeSubsidy = Number(breakdown.one_time) || 0
  const directTotal = breakdown.direct_total !== undefined ? Number(breakdown.direct_total) : totalBenefit
  const loanAccess = Number(breakdown.loan_access) || 0
  const insuranceCover = Number(breakdown.insurance_cover) || 0
  const futurePension = Number(breakdown.future_pension_annual) || 0
  const futurePensionMo = breakdown.future_pension_monthly !== undefined ? Number(breakdown.future_pension_monthly) : Math.round(futurePension / 12)
  const lifetimeBenefit = breakdown.estimated_lifetime_benefit !== undefined ? Number(breakdown.estimated_lifetime_benefit) : directTotal
  const totalPackage = breakdown.total_package !== undefined
    ? Number(breakdown.total_package)
    : directTotal + loanAccess + insuranceCover

  const classifyScheme = (s) => {
    const bt = (s.benefit_type || '').toLowerCase()
    const bf = (s.benefit_frequency || '').toLowerCase()
    if (bt === 'loan' || bt === 'credit') return 'loans'
    if (['insurance', 'cover', 'future_pension', 'registration', 'account', 'in_kind', 'savings', 'employment', 'food', 'service'].includes(bt)) return 'cover'
    if (['one_time', 'one-time', 'lump_sum'].includes(bf) || bt === 'one_time_cash') return 'one_time'
    return 'recurring'
  }
  const filteredSchemes = schemeGroup === 'all' ? schemes : schemes.filter((s) => classifyScheme(s) === schemeGroup)
  const explanation = results.explanation || ''
  const members = results.profile?.family_members || []
  const headMember = members.find((m) => m.relationship === 'self') || members[0] || null
  const byShortName = Object.fromEntries(schemes.map((s) => [s.scheme_name, s]))
  const nameOf = (short) => (byShortName[short] ? schemeFullName(byShortName[short], language) : short)

  const amountLine = (s) => {
    const amount = Number(s.benefit_amount) || 0
    const kind = benefitTypeLabel(s.benefit_type, language)
    const freq = INSURANCE.has(s.benefit_type) ? '' : frequencyLabel(s.benefit_frequency, language)
    return [kind, amount > 0 ? formatRupees(amount) : null, freq].filter(Boolean).join(' · ')
  }

  const summaryBullets = buildBreakdownBullets(breakdown, schemes, language)

  const buildShareText = () => {
    const name = headMember?.name
    const lines = [language === 'hi'
      ? `*नीतिसारथी: ${name ? `${name} जी का परिवार` : 'हमारा परिवार'} ${schemes.length} सरकारी योजनाओं के लिए पात्र है*`
      : `*NitiSarathi: ${name ? `${name}'s family` : 'Our family'} is eligible for ${schemes.length} government schemes*`]
    summaryBullets.forEach((b) => {
      lines.push(`• ${b.label}: ${b.value}${b.schemesText ? ` — ${b.schemesText}` : ''}`)
    })
    lines.push('')
    schemes.slice(0, 15).forEach((s) => lines.push(`• ${schemeTitle(s, language)}`))
    const docNames = documents.map((d) => (typeof d === 'string' ? d : d.name || d.doc_type)).filter(Boolean)
    if (docNames.length) {
      lines.push('', `*${t.docsNeeded}*`)
      docNames.slice(0, 12).forEach((d) => lines.push(`• ${d}`))
    }
    lines.push('', language === 'hi' ? 'नज़दीकी CSC / ग्राम पंचायत पर आवेदन करें।' : 'Apply at your nearest CSC / Gram Panchayat.')
    return lines.join('\n')
  }

  const tabs = [
    ['schemes', `${t.tabs.schemes} (${schemes.length})`],
    ['documents', `${t.tabs.documents} (${documents.length})`],
    ['roadmap', `${t.tabs.roadmap} (${steps.length})`],
    ['family', `${t.tabs.family} (${members.length})`]
  ]

  const memberLine = (m) => [m.age ? `${m.age} ${t.yrs}` : null, t.gender[m.gender], t.rel[m.relationship]].filter(Boolean).join(' · ')

  return (
    <div className="flex-1 overflow-y-auto p-4 sm:p-6">
      <div className="max-w-4xl mx-auto">
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-16 h-16 bg-success/10 rounded-full mb-4">
            <CheckCircle size={32} className="text-success" />
          </div>
          <h1 className="text-2xl font-bold text-text-dark mb-2">{t.title}</h1>
          <p className="text-text-muted">{t.subtitle}</p>
        </div>

        {/* Clear scannable scheme-attributed eligibility summary */}
        <div className="bg-bg-cream border border-border-light rounded-xl p-4 sm:p-5 mb-6 text-sm text-text-dark">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <p className="font-bold text-base">
              {language === 'hi'
                ? `आप ${schemes.length} योजनाओं के लिए पात्र हैं:`
                : `You are eligible for ${schemes.length} schemes:`}
            </p>
            {totalPackage > 0 && (
              <span className="rounded-full bg-white border border-border-light px-3 py-0.5 text-xs font-medium text-text-muted">
                {t.overallPkg}: <strong className="text-text-dark">₹{formatRupeesShort(totalPackage)}</strong>
              </span>
            )}
          </div>
          {summaryBullets.length > 0 ? (
            <SummaryBreakdown breakdown={breakdown} schemes={schemes} language={language} onSelectScheme={jumpToScheme} />
          ) : (
            <p className="text-text-muted">
              {t.summaryLine({
                n: schemes.length,
                monthly: monthlyCash > 0 ? formatRupeesShort(monthlyCash) : 0,
                recurring: recurringCash > 0 ? formatRupeesShort(recurringCash) : 0,
                oneTime: oneTimeSubsidy > 0 ? formatRupeesShort(oneTimeSubsidy) : 0,
                pensionMo: futurePensionMo > 0 ? formatRupeesShort(futurePensionMo) : 0,
                lifetime: lifetimeBenefit > 0 ? formatRupeesShort(lifetimeBenefit) : 0,
                loans: loanAccess > 0 ? formatRupeesShort(loanAccess) : 0,
                cover: insuranceCover > 0 ? formatRupeesShort(insuranceCover) : 0,
              })}
            </p>
          )}
        </div>

        {/* Summary cards */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4 mb-8">
          <div className="bg-primary-orange text-white rounded-xl p-4 sm:p-5 col-span-2 lg:col-span-1">
            <p className="text-white/80 text-xs sm:text-sm mb-1">{t.directTotal}</p>
            <div className="flex items-center gap-1">
              <IndianRupee size={24} />
              <span className="text-2xl sm:text-3xl font-bold">{formatRupeesShort(directTotal)}</span>
            </div>
            <div className="text-white/85 text-xs mt-1.5 space-y-0.5">
              {recurringCash > 0 && (
                <p>{t.monthlyLabel}: ₹{formatRupeesShort(monthlyCash)}{t.perMo} (₹{formatRupeesShort(recurringCash)}{t.perYr})</p>
              )}
              {oneTimeSubsidy > 0 && <p>{t.oneTime}: ₹{formatRupeesShort(oneTimeSubsidy)}</p>}
              {futurePensionMo > 0 && (
                <p>{t.futurePension}: ₹{formatRupeesShort(futurePensionMo)}{t.perMo}</p>
              )}
              {recurringCash === 0 && oneTimeSubsidy === 0 && futurePensionMo === 0 && <p>₹0</p>}
            </div>
          </div>

          <div className="bg-white rounded-xl shadow-card p-4 sm:p-5 col-span-2 lg:col-span-1">
            <p className="text-text-muted text-xs sm:text-sm mb-1">{t.lifetimeTitle}</p>
            <span className="text-2xl sm:text-3xl font-bold text-primary-orange">₹{formatRupeesShort(lifetimeBenefit)}</span>
            <p className="text-[11px] text-text-muted mt-1">{t.lifetimeNote}</p>
          </div>

          <div className="bg-white rounded-xl shadow-card p-4 sm:p-5 col-span-2 lg:col-span-1">
            {loanAccess > 0 && insuranceCover === 0 ? (
              <>
                <p className="text-text-muted text-xs sm:text-sm mb-1 flex items-center gap-1"><Landmark size={14} /> {t.loans}</p>
                <span className="text-2xl sm:text-3xl font-bold text-info">₹{formatRupeesShort(loanAccess)}</span>
              </>
            ) : (
              <>
                <p className="text-text-muted text-xs sm:text-sm mb-1 flex items-center gap-1"><ShieldCheck size={14} /> {t.cover}</p>
                <span className="text-2xl sm:text-3xl font-bold text-info">₹{formatRupeesShort(insuranceCover)}</span>
                {loanAccess > 0 && (
                  <p className="text-xs text-text-muted mt-1 flex items-center gap-1">
                    <Landmark size={12} /> {t.loans} ₹{formatRupeesShort(loanAccess)}
                  </p>
                )}
              </>
            )}
          </div>

          <div className="bg-white rounded-xl shadow-card p-4 sm:p-5 col-span-2 lg:col-span-1">
            <p className="text-text-muted text-xs sm:text-sm mb-1">{t.eligible}</p>
            <span className="text-2xl sm:text-3xl font-bold text-success">{schemes.length}</span>
            <p className="text-xs text-text-muted mt-1">{t.docsNeeded}: {documents.length}</p>
          </div>
        </div>

        {/* Actions */}
        <div className="flex flex-wrap gap-3 mb-8">
          <a href={`https://wa.me/?text=${encodeURIComponent(buildShareText())}`} target="_blank" rel="noopener noreferrer"
            className="inline-flex items-center gap-2 rounded-lg bg-[#25D366] hover:bg-[#1ebe57] text-white font-medium px-4 py-2 transition-colors">
            <MessageCircle size={18} /> {t.share}
          </a>
          {explanation && (
            <button onClick={() => speak(explanation, language)} className="btn-secondary flex items-center gap-2">🔊 {t.readAloud}</button>
          )}
          <button onClick={onStartOver} className="btn-ghost flex items-center gap-2"><RefreshCw size={18} /> {t.startOver}</button>
        </div>

        {/* Tabs */}
        <div className="flex border-b border-border-light mb-6 overflow-x-auto">
          {tabs.map(([id, label]) => (
            <button key={id} onClick={() => setTab(id)}
              className={`px-4 py-2 text-sm font-medium border-b-2 whitespace-nowrap transition-colors ${
                tab === id ? 'border-primary-orange text-primary-orange' : 'border-transparent text-text-muted hover:text-text-dark'}`}>
              {label}
            </button>
          ))}
        </div>

        {tab === 'schemes' && (
          <>
            <div className="flex flex-wrap gap-2 mb-4">
              {[
                ['all', `${t.filterAll} (${schemes.length})`],
                ['recurring', `${t.filterRecurring} (${schemes.filter((s) => classifyScheme(s) === 'recurring').length})`],
                ['one_time', `${t.filterOneTime} (${schemes.filter((s) => classifyScheme(s) === 'one_time').length})`],
                ['loans', `${t.filterLoans} (${schemes.filter((s) => classifyScheme(s) === 'loans').length})`],
                ['cover', `${t.filterCover} (${schemes.filter((s) => classifyScheme(s) === 'cover').length})`],
              ].filter(([id]) => id === 'all' || schemes.some((s) => classifyScheme(s) === id)).map(([id, label]) => (
                <button
                  key={id}
                  onClick={() => setSchemeGroup(id)}
                  className={`px-3 py-1 rounded-full text-xs font-medium border transition-colors ${
                    schemeGroup === id
                      ? 'bg-primary-orange text-white border-primary-orange'
                      : 'bg-white text-text-muted border-border-light hover:text-text-dark'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <section ref={schemesSectionRef} className="mb-8 space-y-3">
              {filteredSchemes.map((s, i) => {
                const open = expanded === s.scheme_id
                const desc = localized(s, 'benefit_description', language) || localized(s, 'description', language)
                const ministry = localized(s, 'ministry', language)
                const reasons = Array.isArray(s.reasons) && s.reasons.length ? s.reasons : (s.reasoning ? [s.reasoning] : [])
                const conditions = Array.isArray(s.approval_conditions) ? s.approval_conditions : []
                const docs = (s.documents_required || []).map((d) => (typeof d === 'string' ? d : localized(d, 'description', language) || d.doc_type))
                const office = localized(s.application, 'offline_office', language) || t.officeDefault
                return (
                  <div
                    key={s.scheme_id || i}
                    id={s.scheme_id ? `scheme-card-${s.scheme_id}` : undefined}
                    className={`bg-white rounded-xl shadow-card overflow-hidden transition-shadow ${open ? 'ring-2 ring-primary-orange/40' : ''}`}
                  >
                    <button onClick={() => setExpanded(open ? null : s.scheme_id)} className="w-full p-4 flex items-center justify-between gap-3 text-left">
                      <div className="flex items-center gap-4 min-w-0">
                        <div className="w-10 h-10 bg-success/10 rounded-full flex items-center justify-center shrink-0">
                          <IndianRupee size={20} className="text-success" />
                        </div>
                        <div className="min-w-0">
                          <h3 className="font-semibold text-text-dark">{schemeFullName(s, language)}</h3>
                          <p className="text-xs text-text-light">{s.scheme_name}</p>
                          <p className="text-sm text-text-muted">{amountLine(s)}</p>
                          {conditions.length > 0 && (
                            <p className="text-[11px] text-warning mt-0.5 truncate">{t.conditionsBadge}: {conditions[0]}</p>
                          )}
                        </div>
                      </div>
                      <div className="flex items-center gap-3 shrink-0">
                        <StatusBadge variant="success">{t.eligibleBadge}</StatusBadge>
                        {open ? <ChevronUp size={20} className="text-text-muted" /> : <ChevronDown size={20} className="text-text-muted" />}
                      </div>
                    </button>
                    {open && (
                      <div className="px-4 pb-4 border-t border-border-light pt-4 space-y-4">
                        {desc && (
                          <div className="rounded-lg bg-bg-cream border border-border-light p-3">
                            <p className="text-xs font-semibold text-text-muted mb-1">{t.whatYouGet}</p>
                            <p className="text-sm text-text-dark">{desc}</p>
                          </div>
                        )}
                        {reasons.length > 0 && (
                          <div className="rounded-lg bg-success/5 border border-success/20 p-3">
                            <p className="text-sm font-semibold text-text-dark mb-1">{t.why}</p>
                            <p className="text-sm text-text-muted mb-1">{t.whyLead}</p>
                            <ul className="space-y-1">
                              {reasons.map((r) => (
                                <li key={r} className="flex gap-2 text-sm text-text-dark"><CheckCircle size={15} className="text-success mt-0.5 shrink-0" /> {r}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                        {conditions.length > 0 && (
                          <div className="rounded-lg bg-warning/10 border border-warning/30 p-3">
                            <p className="text-sm font-semibold text-text-dark mb-1 flex items-center gap-1.5">
                              <AlertTriangle size={15} className="text-warning shrink-0" /> {t.conditionsTitle}
                            </p>
                            <ul className="space-y-1">
                              {conditions.map((c) => (
                                <li key={c} className="text-sm text-text-dark">• {c}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                        <div className="grid sm:grid-cols-2 gap-4">
                          <div>
                            <p className="text-sm text-text-muted">{t.applicant}</p>
                            <p className="text-text-dark">{(s.qualifying_member_names || []).join(', ') || headMember?.name || '—'}</p>
                          </div>
                          <div>
                            <p className="text-sm text-text-muted">{t.category}</p>
                            <p className="text-text-dark">{categoryLabel(s.category, language)}</p>
                          </div>
                          {ministry && (
                            <div className="sm:col-span-2">
                              <p className="text-sm text-text-muted">{t.ministry}</p>
                              <p className="text-sm text-text-dark">{ministry}</p>
                            </div>
                          )}
                          <div className="sm:col-span-2">
                            <p className="text-sm text-text-muted mb-1">{t.whereApply}</p>
                            <p className="text-sm text-text-dark">{office}</p>
                            <div className="flex flex-wrap gap-4 mt-1">
                              {s.application?.portal && (
                                <a href={s.application.portal} target="_blank" rel="noopener noreferrer" className="text-sm text-primary-orange underline inline-flex items-center gap-1">
                                  {t.applyOnline} <ExternalLink size={12} />
                                </a>
                              )}
                              {s.source_url && s.source_url !== s.application?.portal && (
                                <a href={s.source_url} target="_blank" rel="noopener noreferrer" className="text-sm text-info underline inline-flex items-center gap-1">
                                  {t.officialSource} <ExternalLink size={12} />
                                </a>
                              )}
                            </div>
                          </div>
                          {docs.length > 0 && (
                            <div className="sm:col-span-2">
                              <p className="text-sm text-text-muted mb-2">{t.requiredDocs}</p>
                              <div className="flex flex-wrap gap-2">{docs.map((d) => <span key={d} className="badge-gray">{d}</span>)}</div>
                            </div>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                )
              })}
            </section>

            <section className="mb-8">
              <h2 className="text-lg font-semibold text-text-dark mb-4 flex items-center gap-2">
                <AlertTriangle size={20} className="text-warning" /> {t.nearTitle}
              </h2>
              {nearMiss.length === 0 ? (
                <div className="bg-white rounded-xl shadow-card p-6 text-sm text-text-muted">{t.nearNone}</div>
              ) : (
                <div className="bg-white rounded-xl shadow-card overflow-x-auto">
                  <table className="min-w-full text-sm">
                    <thead className="bg-bg-cream">
                      <tr>{t.nearCols.map((c) => <th key={c} className="px-4 py-3 text-left font-semibold text-text-dark">{c}</th>)}</tr>
                    </thead>
                    <tbody className="divide-y divide-border-light">
                      {nearMiss.map((s, i) => (
                        <tr key={`${s.scheme_name}-${i}`}>
                          <td className="px-4 py-3 text-text-dark font-medium">{schemeTitle(s, language)}</td>
                          <td className="px-4 py-3 text-text-dark">{(s.how_to_qualify || []).join('; ')}</td>
                          <td className="px-4 py-3 text-text-muted">
                            <div>{s.visit_office || t.officeDefault}</div>
                            {s.apply_online && <a href={s.apply_online} target="_blank" rel="noopener noreferrer" className="text-primary-orange underline">{t.portal}</a>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {alternates.length > 0 && (
              <section className="mb-8">
                <h2 className="text-lg font-semibold text-text-dark mb-4">{t.alternates}</h2>
                <ul className="bg-white rounded-xl shadow-card divide-y divide-border-light">
                  {alternates.map((s, i) => (
                    <li key={`${s.scheme_name}-${i}`} className="px-4 py-3 text-sm">
                      <span className="font-medium text-text-dark">{nameOf(s.scheme_name)}</span>
                      <span className="text-text-muted"> · {categoryLabel(s.category, language)}</span>
                      {language !== 'hi' && s.message && <p className="text-text-muted">{s.message}</p>}
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </>
        )}

        {tab === 'documents' && (
          <section className="mb-8">
            <h2 className="text-lg font-semibold text-text-dark mb-2 flex items-center gap-2">
              <FileCheck size={20} className="text-primary-orange" /> {t.docsTitle}
            </h2>
            <p className="text-sm text-text-muted mb-4">{t.docsNote}</p>
            <div className="bg-white rounded-xl shadow-card divide-y divide-border-light">
              {documents.map((doc, i) => {
                const have = doc.status === 'available'
                const forSchemes = (doc.required_for || doc.schemes || []).map(nameOf)
                return (
                  <div key={i} className="p-4 flex items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <div className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 ${have ? 'bg-success/10' : 'bg-warning/10'}`}>
                        {have ? <CheckCircle size={16} className="text-success" /> : <FileText size={16} className="text-warning" />}
                      </div>
                      <div>
                        <p className="font-medium text-text-dark">{doc.display_name || doc.name || doc}</p>
                        {forSchemes.length > 0 && (
                          <p className="text-xs text-text-muted">{t.requiredFor}: {forSchemes.slice(0, 6).join(', ')}{forSchemes.length > 6 ? ` +${forSchemes.length - 6}` : ''}</p>
                        )}
                        {!have && doc.where_to_get && <p className="text-xs text-text-muted">{t.getAt}: {doc.where_to_get}</p>}
                      </div>
                    </div>
                    <StatusBadge variant={have ? 'success' : doc.mandatory ? 'error' : 'warning'}>
                      {have ? t.have : doc.mandatory ? t.required : t.recommended}
                    </StatusBadge>
                  </div>
                )
              })}
            </div>
          </section>
        )}

        {tab === 'roadmap' && (
          <section className="mb-8">
            <h2 className="text-lg font-semibold text-text-dark mb-4 flex items-center gap-2">
              <Clock size={20} className="text-primary-orange" /> {t.roadmapTitle}
            </h2>
            <div className="space-y-4">
              {steps.map((step, i) => {
                const office = localized(step, 'visit_office', language)
                return (
                  <div key={i} className="bg-white rounded-xl shadow-card p-4">
                    <div className="flex items-start gap-4">
                      <div className="w-8 h-8 bg-primary-orange/10 rounded-full flex items-center justify-center flex-shrink-0">
                        <span className="text-sm font-bold text-primary-orange">{step.step_number || i + 1}</span>
                      </div>
                      <div className="flex-1">
                        <h3 className="font-semibold text-text-dark mb-1">{localized(step, 'title', language)}</h3>
                        {localized(step, 'description', language) && <p className="text-sm text-text-muted mb-1">{localized(step, 'description', language)}</p>}
                        {office && <p className="text-sm text-text-muted mb-1">{t.whereApply}: {office}</p>}
                        <div className="flex flex-wrap gap-4 text-xs text-text-muted">
                          {step.applicant && <span>{t.applicant}: {step.applicant}</span>}
                          {step.estimated_days && <span>~{step.estimated_days} {t.days}</span>}
                          {Number(step.benefit_amount) > 0 && <span className="text-success font-medium">{formatRupees(step.benefit_amount)}</span>}
                        </div>
                      </div>
                      <StatusBadge variant={step.status === 'completed' ? 'success' : 'info'}>
                        {step.status === 'completed' ? t.done : t.pending}
                      </StatusBadge>
                    </div>
                  </div>
                )
              })}
            </div>
          </section>
        )}

        {tab === 'family' && (
          <section className="mb-8">
            <h2 className="text-lg font-semibold text-text-dark mb-4">{t.familyTitle}</h2>
            <div className="bg-white rounded-xl shadow-card p-6 flex flex-col items-center">
              {headMember && (
                <div className="px-4 py-3 rounded-xl bg-primary-orange/10 border border-primary-orange/20 text-center mb-4 min-w-[220px]">
                  <p className="font-semibold text-text-dark">{headMember.name || t.head}</p>
                  <p className="text-xs text-text-muted">{memberLine(headMember)}</p>
                </div>
              )}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 w-full">
                {members.filter((m) => m !== headMember).map((m, i) => (
                  <div key={`${m.name || 'm'}-${i}`} className="px-4 py-3 rounded-xl bg-bg-cream border border-border-light text-center">
                    <p className="font-medium text-text-dark">{m.name || t.rel[m.relationship] || '—'}</p>
                    <p className="text-xs text-text-muted">{memberLine(m)}</p>
                  </div>
                ))}
              </div>
            </div>
          </section>
        )}

        {explanation && (
          <section className="bg-bg-cream rounded-xl p-6">
            <h2 className="text-lg font-semibold text-text-dark mb-4">{t.summary}</h2>
            <p className="text-text-dark whitespace-pre-wrap">{explanation}</p>
          </section>
        )}
      </div>
    </div>
  )
}

export default ResultsDashboard
