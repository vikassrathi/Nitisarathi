import { useState } from 'react'
import { IndianRupee, FileText, RefreshCw, ChevronDown, ChevronUp, AlertTriangle, CheckCircle, Clock, FileCheck, MessageCircle, ShieldCheck, Landmark, ExternalLink } from 'lucide-react'
import { formatRupees, formatRupeesShort } from '../../utils/format'
import { speak } from '../../services/speechService'
import StatusBadge from '../Common/StatusBadge'
import { schemeTitle, schemeFullName, categoryLabel, frequencyLabel, benefitTypeLabel, localized } from '../../utils/i18n'

const T = {
  en: {
    title: 'Your eligibility results', subtitle: 'Based on what you told us',
    cash: 'Direct cash benefit', cashNote: 'Money paid to you (first year)', cover: 'Insurance cover', loans: 'Loans up to',
    eligible: 'Eligible schemes', docsNeeded: 'Documents needed',
    share: 'Share on WhatsApp', readAloud: 'Read aloud', startOver: 'Start over',
    tabs: { schemes: 'Schemes', documents: 'Documents', roadmap: 'Steps', family: 'Family' },
    eligibleBadge: 'Eligible', applicant: 'For', category: 'Category', whereApply: 'Where to apply', applyOnline: 'Apply online',
    why: 'Why you qualify', whyLead: 'You qualify because:', requiredDocs: 'Documents needed',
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
    cash: 'सीधा नकद लाभ', cashNote: 'आपके खाते में आने वाली राशि (पहला साल)', cover: 'बीमा कवर', loans: 'ऋण (लोन)',
    eligible: 'पात्र योजनाएँ', docsNeeded: 'ज़रूरी दस्तावेज़',
    share: 'WhatsApp पर भेजें', readAloud: 'सुनिए', startOver: 'नई जाँच',
    tabs: { schemes: 'योजनाएँ', documents: 'दस्तावेज़', roadmap: 'आगे के कदम', family: 'परिवार' },
    eligibleBadge: 'पात्र', applicant: 'किसके लिए', category: 'श्रेणी', whereApply: 'कहाँ आवेदन करें', applyOnline: 'ऑनलाइन आवेदन',
    why: 'आप पात्र क्यों हैं', whyLead: 'इन कारणों से आप इस योजना के लिए पात्र हैं:', requiredDocs: 'ज़रूरी दस्तावेज़',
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

  if (!results) return null

  const schemes = results.final_schemes || []
  const nearMiss = (results.near_miss_schemes || []).filter((s) => s?.scheme_name)
  const alternates = (results.alternate_schemes || []).filter((s) => s?.scheme_name)
  const totalBenefit = Number(results.total_benefit) || 0
  const documents = results.documents_required || []
  const steps = results.roadmap_steps || []
  const breakdown = results.benefit_breakdown || {}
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

  const buildShareText = () => {
    const name = headMember?.name
    const lines = [language === 'hi'
      ? `*नीतिसारथी: ${name ? `${name} जी का परिवार` : 'हमारा परिवार'} ${schemes.length} सरकारी योजनाओं के लिए पात्र है*`
      : `*NitiSarathi: ${name ? `${name}'s family` : 'Our family'} is eligible for ${schemes.length} government schemes*`]
    lines.push(`${t.cash}: ${formatRupees(totalBenefit)}`)
    if (breakdown.insurance_cover) lines.push(`${t.cover}: ${formatRupees(breakdown.insurance_cover)}`)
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

        {/* Summary cards */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4 mb-8">
          <div className="bg-primary-orange text-white rounded-xl p-4 sm:p-6 col-span-2 lg:col-span-1">
            <p className="text-white/80 text-sm mb-1">{t.cash}</p>
            <div className="flex items-center gap-1">
              <IndianRupee size={28} />
              <span className="text-3xl font-bold">{formatRupeesShort(totalBenefit)}</span>
            </div>
            <p className="text-white/70 text-xs mt-1">{t.cashNote}</p>
          </div>
          <div className="bg-white rounded-xl shadow-card p-4 sm:p-6 col-span-2 lg:col-span-1">
            <p className="text-text-muted text-sm mb-1 flex items-center gap-1"><ShieldCheck size={14} /> {t.cover}</p>
            <span className="text-2xl font-bold text-info">₹{formatRupeesShort(breakdown.insurance_cover || 0)}</span>
            {breakdown.loan_access > 0 && (
              <p className="text-xs text-text-muted mt-1 flex items-center gap-1">
                <Landmark size={12} /> {t.loans} ₹{formatRupeesShort(breakdown.loan_access)}
              </p>
            )}
          </div>
          <div className="bg-white rounded-xl shadow-card p-4 sm:p-6">
            <p className="text-text-muted text-sm mb-1">{t.eligible}</p>
            <span className="text-3xl font-bold text-success">{schemes.length}</span>
          </div>
          <div className="bg-white rounded-xl shadow-card p-4 sm:p-6">
            <p className="text-text-muted text-sm mb-1">{t.docsNeeded}</p>
            <span className="text-3xl font-bold text-primary-orange">{documents.length}</span>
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
            <section className="mb-8 space-y-3">
              {schemes.map((s, i) => {
                const open = expanded === s.scheme_id
                const reasons = Array.isArray(s.reasons) && s.reasons.length ? s.reasons : (s.reasoning ? [s.reasoning] : [])
                const docs = (s.documents_required || []).map((d) => (typeof d === 'string' ? d : localized(d, 'description', language) || d.doc_type))
                const office = localized(s.application, 'offline_office', language) || t.officeDefault
                return (
                  <div key={s.scheme_id || i} className="bg-white rounded-xl shadow-card overflow-hidden">
                    <button onClick={() => setExpanded(open ? null : s.scheme_id)} className="w-full p-4 flex items-center justify-between gap-3 text-left">
                      <div className="flex items-center gap-4 min-w-0">
                        <div className="w-10 h-10 bg-success/10 rounded-full flex items-center justify-center shrink-0">
                          <IndianRupee size={20} className="text-success" />
                        </div>
                        <div className="min-w-0">
                          <h3 className="font-semibold text-text-dark">{schemeFullName(s, language)}</h3>
                          <p className="text-xs text-text-light">{s.scheme_name}</p>
                          <p className="text-sm text-text-muted">{amountLine(s)}</p>
                        </div>
                      </div>
                      <div className="flex items-center gap-3 shrink-0">
                        <StatusBadge variant="success">{t.eligibleBadge}</StatusBadge>
                        {open ? <ChevronUp size={20} className="text-text-muted" /> : <ChevronDown size={20} className="text-text-muted" />}
                      </div>
                    </button>
                    {open && (
                      <div className="px-4 pb-4 border-t border-border-light pt-4 space-y-4">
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
                        <div className="grid sm:grid-cols-2 gap-4">
                          <div>
                            <p className="text-sm text-text-muted">{t.applicant}</p>
                            <p className="text-text-dark">{(s.qualifying_member_names || []).join(', ') || headMember?.name || '—'}</p>
                          </div>
                          <div>
                            <p className="text-sm text-text-muted">{t.category}</p>
                            <p className="text-text-dark">{categoryLabel(s.category, language)}</p>
                          </div>
                          <div className="sm:col-span-2">
                            <p className="text-sm text-text-muted mb-1">{t.whereApply}</p>
                            <p className="text-sm text-text-dark">{office}</p>
                            {s.application?.portal && (
                              <a href={s.application.portal} target="_blank" rel="noopener noreferrer" className="text-sm text-primary-orange underline inline-flex items-center gap-1">
                                {t.applyOnline} <ExternalLink size={12} />
                              </a>
                            )}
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
