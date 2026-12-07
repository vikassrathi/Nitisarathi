import { useState, useEffect, useRef } from 'react'
import { useLocation } from 'react-router-dom'
import { Mic, FileText, BarChart3, Play, CheckCircle2 } from 'lucide-react'
import VoiceAssistant from '../components/Voice/VoiceAssistant'
import LiveForm from '../components/Voice/LiveForm'
import ApplicationForms from '../components/Forms/ApplicationForms'
import ResultsDashboard from '../components/Results/ResultsDashboard'
import { getPipelineResults } from '../services/api'
import { formatRupeesShort } from '../utils/format'
import { sampleFamilies } from '../data/sampleFamilies'
import { saveRecentCheck, saveLastProfile, getLastProfile } from '../utils/recentChecks'

const T = {
  en: {
    talk: 'Speak', forms: 'Application forms', report: 'Report', demo: 'Watch a demo',
    demoAll: 'All', demoFamily: 'Family & Rural', demoStartup: 'Startup & MSME',
    ready: (n) => `You qualify for ${n} schemes. Your forms are filled and ready.`, viewForms: 'View my forms', viewReport: 'View report',
    totalPkg: 'Total eligible package', directBenefit: 'Direct benefit', lifetimeBenefit: 'Est. lifetime benefit', coverLoans: 'Cover & loans',
    tagline: 'Fill government scheme applications just by speaking',
    focus: 'Checking one scheme for you', focusKnown: 'I already have your family details, so I will only ask what is missing.',
    focusTap: 'Tap the mic to start.'
  },
  hi: {
    talk: 'बोलिए', forms: 'आवेदन फ़ॉर्म', report: 'रिपोर्ट', demo: 'डेमो देखें',
    demoAll: 'सभी', demoFamily: 'परिवार व ग्रामीण', demoStartup: 'स्टार्टअप व MSME',
    ready: (n) => `आप ${n} योजनाओं के लिए पात्र हैं। आपके फ़ॉर्म भरकर तैयार हैं।`, viewForms: 'मेरे फ़ॉर्म देखें', viewReport: 'रिपोर्ट देखें',
    totalPkg: 'कुल पात्र पैकेज', directBenefit: 'सीधा लाभ', lifetimeBenefit: 'आजीवन लाभ', coverLoans: 'बीमा व लोन',
    tagline: 'सरकारी योजनाओं के फ़ॉर्म, सिर्फ़ बोलकर भरें',
    focus: 'एक योजना की जाँच', focusKnown: 'आपके परिवार की जानकारी पहले से है, इसलिए सिर्फ़ बाकी सवाल पूछे जाएँगे।',
    focusTap: 'शुरू करने के लिए माइक दबाइए।'
  }
}

function ChatPage({ language, appStatus, onNewCheck }) {
  const t = T[language] || T.en
  const location = useLocation()
  const assistantRef = useRef(null)
  const [tab, setTab] = useState('talk')
  const [profile, setProfile] = useState({})
  const [results, setResults] = useState(null)
  const [summaryFallback, setSummaryFallback] = useState(null)
  const [busy, setBusy] = useState(false)
  const [demoRunning, setDemoRunning] = useState(false)
  const [demoTrack, setDemoTrack] = useState('all')
  // From "Check my eligibility" on a scheme: check that scheme, reusing the family details we already have
  const focusScheme = location.state?.checkScheme || null
  const focusName = location.state?.schemeName || null
  const [knownProfile] = useState(() => (focusScheme ? getLastProfile() : null))

  // A recent check (/?session_id=...) opens straight on its forms
  useEffect(() => {
    const sessionId = new URLSearchParams(location.search).get('session_id')
    if (!sessionId) return
    getPipelineResults(sessionId)
      .then((data) => {
        if (!data) return
        setResults(data)
        setProfile(data.profile || {})
        setTab('forms')
      })
      .catch(() => {})
  }, [location.search])

  const handleComplete = async (sessionId, turnSummary) => {
    if (turnSummary) setSummaryFallback(turnSummary)
    const data = await getPipelineResults(sessionId).catch(() => null)
    if (!data) return
    setResults({ ...data, session_id: sessionId })
    saveLastProfile(data.profile)
    const head = (data.profile?.family_members || []).find((m) => m.relationship === 'self')
    saveRecentCheck({
      id: sessionId,
      title: head?.name ? `${head.name}'s family` : 'Family check',
      schemes: (data.final_schemes || []).length,
      at: new Date().toISOString()
    })
  }

  const runDemo = async (family) => {
    setResults(null)
    setSummaryFallback(null)
    setProfile({})
    setDemoRunning(true)
    try {
      await assistantRef.current?.runDemo(family)
    } finally {
      setDemoRunning(false)
    }
  }

  const tabs = [
    { id: 'talk', label: t.talk, icon: Mic },
    { id: 'forms', label: t.forms, icon: FileText, disabled: !results, badge: results ? (results.final_schemes || []).length + 1 : null },
    { id: 'report', label: t.report, icon: BarChart3, disabled: !results }
  ]

  return (
    <div className="h-[calc(100vh-4rem)] flex flex-col">
      {/* Tabs */}
      <div className="flex items-center gap-1 px-3 sm:px-6 pt-3 border-b border-border-light bg-white shrink-0 overflow-x-auto">
        {tabs.map(({ id, label, icon: Icon, disabled, badge }) => (
          <button
            key={id}
            disabled={disabled}
            onClick={() => setTab(id)}
            className={`inline-flex items-center gap-2 px-3 sm:px-4 py-2.5 text-sm font-medium border-b-2 -mb-px whitespace-nowrap transition-colors disabled:opacity-40 ${
              tab === id ? 'border-primary-orange text-primary-orange' : 'border-transparent text-text-muted hover:text-text-dark'
            }`}
          >
            <Icon size={16} /> {label}
            {badge ? <span className="rounded-full bg-success text-white text-[11px] px-1.5">{badge}</span> : null}
          </button>
        ))}
        <span className="ml-auto hidden md:block text-xs text-text-light pr-1">{t.tagline}</span>
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto">
        {/* Speak: assistant + live form (kept mounted so audio isn't cut off) */}
        <div className={tab === 'talk' ? 'block' : 'hidden'}>
          <div className="max-w-6xl mx-auto grid lg:grid-cols-[1fr_340px] gap-6 p-4 sm:p-6">
            <div>
              <VoiceAssistant
                ref={assistantRef}
                language={language}
                llmEnabled={Boolean(appStatus?.llm_enabled)}
                onProfile={setProfile}
                onComplete={handleComplete}
                onBusyChange={setBusy}
                knownProfile={knownProfile}
                focusScheme={focusScheme}
              />

              {focusScheme && !results && (
                <div className="mt-6 max-w-2xl mx-auto rounded-2xl bg-primary-orange/5 border border-primary-orange/20 p-4 text-center text-sm">
                  <p className="font-medium text-text-dark">{t.focus}{focusName ? `: ${focusName}` : ''}</p>
                  <p className="text-text-muted">{knownProfile ? `${t.focusKnown} ` : ''}{t.focusTap}</p>
                </div>
              )}

              {(results || summaryFallback) && (() => {
                const bb = results?.benefit_breakdown || summaryFallback || {}
                const schemeCount = (results?.final_schemes || []).length || summaryFallback?.schemes || 0
                const directTotal = Number(bb.direct_total ?? results?.total_benefit ?? 0)
                const lifetimeTotal = Number(bb.estimated_lifetime_benefit ?? 0)
                const coverAndLoans = (Number(bb.insurance_cover) || 0) + (Number(bb.loan_access) || 0)
                const totalPackage = Number(bb.total_package ?? (directTotal + coverAndLoans))
                const stats = [
                  totalPackage > 0 ? [t.totalPkg, `₹${formatRupeesShort(totalPackage)}`, true] : null,
                  directTotal > 0 ? [t.directBenefit, `₹${formatRupeesShort(directTotal)}`, false] : null,
                  lifetimeTotal > 0 ? [t.lifetimeBenefit, `₹${formatRupeesShort(lifetimeTotal)}`, false] : null,
                  coverAndLoans > 0 ? [t.coverLoans, `₹${formatRupeesShort(coverAndLoans)}`, false] : null,
                ].filter(Boolean)
                return (
                  <div className="mt-6 max-w-2xl mx-auto rounded-2xl bg-success/10 border border-success/30 p-4 sm:p-5 text-center">
                    <p className="font-bold text-text-dark flex items-center justify-center gap-2">
                      <CheckCircle2 size={18} className="text-success shrink-0" /> {t.ready(schemeCount)}
                    </p>
                    {stats.length > 0 && (
                      <div className="mt-3 grid grid-cols-2 sm:grid-cols-4 gap-2 text-left">
                        {stats.map(([label, val, accent]) => (
                          <div key={label} className="rounded-xl bg-white border border-border-light px-3 py-2">
                            <p className="text-[11px] text-text-muted">{label}</p>
                            <p className={`text-base font-bold ${accent ? 'text-primary-orange' : 'text-text-dark'}`}>{val}</p>
                          </div>
                        ))}
                      </div>
                    )}
                    {results && (
                      <div className="mt-4 flex flex-wrap justify-center gap-2">
                        <button onClick={() => setTab('forms')} className="btn-primary text-sm">{t.viewForms}</button>
                        <button onClick={() => setTab('report')} className="btn-secondary text-sm">{t.viewReport}</button>
                      </div>
                    )}
                  </div>
                )
              })()}

              {!results && !focusScheme && (
                <div className="mt-8 max-w-3xl mx-auto">
                  <div className="flex flex-wrap items-center justify-center gap-2 mb-3">
                    <span className="text-xs text-text-muted">{t.demo}:</span>
                    {[
                      ['all', `${t.demoAll} (${sampleFamilies.length})`],
                      ['family', `${t.demoFamily} (${sampleFamilies.filter((d) => (d.track || 'family') === 'family').length})`],
                      ['startup', `${t.demoStartup} (${sampleFamilies.filter((d) => d.track === 'startup').length})`],
                    ].map(([id, label]) => (
                      <button
                        key={id}
                        type="button"
                        onClick={() => setDemoTrack(id)}
                        className={`px-2.5 py-0.5 rounded-full text-xs border transition-colors ${
                          demoTrack === id
                            ? 'bg-primary-orange text-white border-primary-orange'
                            : 'bg-white text-text-muted border-border-light hover:text-text-dark'
                        }`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                  <div className="flex flex-wrap justify-center gap-2 max-h-44 overflow-y-auto px-1">
                    {sampleFamilies
                      .filter((d) => demoTrack === 'all' || (d.track || 'family') === demoTrack)
                      .map((family) => (
                        <button
                          key={family.id}
                          disabled={busy || demoRunning}
                          onClick={() => runDemo(family)}
                          className="inline-flex items-center gap-1.5 rounded-full border border-border-light bg-white px-3 py-1 text-xs sm:text-sm text-text-dark hover:border-primary-orange disabled:opacity-50"
                          title={family.subtitle[language] || family.subtitle.en}
                        >
                          <span>{family.emoji}</span> {family.title[language] || family.title.en}
                          <Play size={11} className="text-primary-orange" />
                        </button>
                      ))}
                  </div>
                </div>
              )}
            </div>

            <LiveForm profile={profile} language={language} />
          </div>
        </div>

        {tab === 'forms' && (
          <div className="p-4 sm:p-6">
            <ApplicationForms results={results} language={language} />
          </div>
        )}

        {tab === 'report' && results && (
          <ResultsDashboard results={results} onStartOver={onNewCheck} language={language} />
        )}
      </div>
    </div>
  )
}

export default ChatPage
