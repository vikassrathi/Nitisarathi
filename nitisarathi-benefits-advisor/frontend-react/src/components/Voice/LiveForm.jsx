import { useEffect, useRef, useState } from 'react'
import { FileText, CheckCircle2 } from 'lucide-react'
import { formatRupees } from '../../utils/format'
import { rationLabel, casteLabel, educationLabel, placeName } from '../../utils/i18n'

const L = {
  en: {
    title: 'Your application form', subtitle: 'Fills itself as you speak',
    location: 'Address', state: 'State', district: 'District', area: 'Area', village: 'Village', city: 'City',
    family: 'Family members', name: 'Name', age: 'Age', relation: 'Relation', work: 'Work', notes: 'Notes',
    household: 'Household', income: 'Annual income', land: 'Land', ration: 'Ration card', house: 'House',
    category: 'Category', bank: 'Bank account', yes: 'Yes', no: 'No', acres: 'acres', none: 'None',
    empty: '—', filled: 'filled',
    startup: 'Startup details', sector: 'Sector', stage: 'Stage / Entity', dpiit: 'DPIIT Startup', udyam: 'Udyam MSME',
    years: 'Years active', turnover: 'Annual turnover', founder: 'Founder', docs: 'Uploaded docs',
    male: 'Male', female: 'Female',
    rel: { self: 'Self', spouse: 'Spouse', child: 'Child', parent: 'Parent', sibling: 'Sibling', grandparent: 'Grandparent', grandchild: 'Grandchild', in_law: 'In-law', other: 'Other' },
    pregnant: 'pregnant', widow: 'widow', disability: 'disability', student: 'student'
  },
  hi: {
    title: 'आपका आवेदन फ़ॉर्म', subtitle: 'आप बोलते जाइए, फ़ॉर्म अपने-आप भरता जाएगा',
    location: 'पता', state: 'राज्य', district: 'ज़िला', area: 'क्षेत्र', village: 'गाँव', city: 'शहर',
    family: 'परिवार के सदस्य', name: 'नाम', age: 'उम्र', relation: 'रिश्ता', work: 'काम', notes: 'विशेष',
    household: 'परिवार की जानकारी', income: 'सालाना आय', land: 'ज़मीन', ration: 'राशन कार्ड', house: 'मकान',
    category: 'श्रेणी', bank: 'बैंक खाता', yes: 'हाँ', no: 'नहीं', acres: 'एकड़', none: 'नहीं',
    empty: '—', filled: 'भरा गया',
    startup: 'स्टार्टअप विवरण', sector: 'सेक्टर', stage: 'स्टेज / कंपनी', dpiit: 'DPIIT मान्यता', udyam: 'उद्यम MSME',
    years: 'कंपनी की आयु', turnover: 'सालाना टर्नओवर', founder: 'संस्थापक', docs: 'अपलोड दस्तावेज़',
    male: 'पुरुष', female: 'महिला',
    rel: { self: 'स्वयं', spouse: 'पति/पत्नी', child: 'संतान', parent: 'माता/पिता', sibling: 'भाई/बहन', grandparent: 'दादा-दादी/नाना-नानी', grandchild: 'पोता-पोती', in_law: 'बहू/दामाद', other: 'अन्य' },
    pregnant: 'गर्भवती', widow: 'विधवा', disability: 'दिव्यांग', student: 'विद्यार्थी'
  }
}

const OCCUPATION = {
  en: { farmer: 'Farmer', agricultural_laborer: 'Farm labourer', laborer: 'Labourer', street_vendor: 'Street vendor',
    artisan: 'Artisan', domestic_worker: 'Domestic worker', ex_serviceman: 'Ex-serviceman',
    safai_karamchari: 'Safai Karamchari', health_worker: 'Health worker', artist: 'Artist',
    sportsperson: 'Sportsperson', journalist: 'Journalist', fisherman: 'Fisherman',
    tea_garden_worker: 'Tea-garden tribe/worker', teacher: 'Teacher', faculty: 'Faculty',
    sharecropper: 'Sharecropper', tenant_farmer: 'Tenant farmer',
    self_employed: 'Self-employed', employed: 'Employed',
    student: 'Student', homemaker: 'Homemaker', unemployed: 'Unemployed', retired: 'Retired', other: 'Other' },
  hi: { farmer: 'किसान', agricultural_laborer: 'खेत मज़दूर', laborer: 'मज़दूर', street_vendor: 'रेहड़ी/ठेला',
    artisan: 'कारीगर', domestic_worker: 'घरेलू कामगार', ex_serviceman: 'भूतपूर्व सैनिक',
    safai_karamchari: 'सफाई कर्मचारी', health_worker: 'स्वास्थ्य कर्मी', artist: 'कलाकार',
    sportsperson: 'खिलाड़ी', journalist: 'पत्रकार', fisherman: 'मछुआरा',
    tea_garden_worker: 'चाय बागान कर्मी', teacher: 'शिक्षक', faculty: 'फैकल्टी/प्रोफेसर',
    sharecropper: 'बटाईदार किसान', tenant_farmer: 'पट्टेदार किसान',
    self_employed: 'स्व-रोज़गार', employed: 'नौकरी',
    student: 'विद्यार्थी', homemaker: 'गृहिणी', unemployed: 'बेरोज़गार', retired: 'सेवानिवृत्त', other: 'अन्य' }
}
const HOUSE = { en: { kutcha: 'Kutcha', semi_pucca: 'Semi-pucca', pucca: 'Pucca', homeless: 'No house' },
  hi: { kutcha: 'कच्चा', semi_pucca: 'अर्ध-पक्का', pucca: 'पक्का', homeless: 'घर नहीं' } }

// Flatten the profile so we can tell which fields just changed
function flatten(profile) {
  const out = {}
  const loc = profile?.location || {}
  Object.entries(loc).forEach(([k, v]) => { out[`loc.${k}`] = v })
  Object.entries(profile?.household || {}).forEach(([k, v]) => { out[`hh.${k}`] = JSON.stringify(v) })
  Object.entries(profile?.startup || {}).forEach(([k, v]) => { out[`st.${k}`] = JSON.stringify(v) })
  ;(profile?.family_members || []).forEach((m, i) => Object.entries(m).forEach(([k, v]) => { out[`m${i}.${k}`] = v }))
  return out
}

function Row({ label, value, fresh, emptyText }) {
  const filled = value !== undefined && value !== null && value !== ''
  return (
    <div className={`flex items-baseline justify-between gap-3 px-3 py-2 rounded-lg transition-colors duration-700 ${fresh ? 'bg-success/15' : ''}`}>
      <span className="text-xs text-text-muted shrink-0">{label}</span>
      <span className={`text-sm text-right ${filled ? 'font-medium text-text-dark' : 'text-text-light'}`}>
        {filled ? value : emptyText}
      </span>
    </div>
  )
}

function LiveForm({ profile, language }) {
  const t = L[language] || L.en
  const occ = OCCUPATION[language] || OCCUPATION.en
  const house = HOUSE[language] || HOUSE.en
  const prev = useRef({})
  const [fresh, setFresh] = useState(new Set())

  useEffect(() => {
    const now = flatten(profile)
    const changed = new Set(Object.keys(now).filter((k) => now[k] !== prev.current[k] && now[k] != null))
    prev.current = now
    if (changed.size) {
      setFresh(changed)
      const timer = setTimeout(() => setFresh(new Set()), 2200)
      return () => clearTimeout(timer)
    }
  }, [profile])

  const loc = profile?.location || {}
  const hh = profile?.household || {}
  const st = profile?.startup || {}
  const isStartup = profile?.track === 'startup' || Boolean(profile?.startup && Object.keys(st).length)
  const members = profile?.family_members || []
  const docs = profile?.extracted_documents || {}
  const isFresh = (prefix) => [...fresh].some((k) => k.startsWith(prefix))

  const required = isStartup
    ? [st.sector, loc.state, loc.district, st.entity_type, st.annual_turnover, st.founder_age || members[0]?.age, st.founder_gender || members[0]?.gender]
    : [loc.state, loc.district, members[0]?.name, members[0]?.age, hh.total_annual_income,
       hh.land_acres, hh.ration_card_type, hh.housing_type, hh.caste_category, hh.has_bank_account]
  const done = required.filter((v) => v !== undefined && v !== null && v !== '').length

  const yesNo = (v) => (v === true ? t.yes : v === false ? t.no : null)
  const genderLabel = (g) => (g === 'male' ? t.male : g === 'female' ? t.female : null)
  const notes = (m) => [
    m.occupation === 'student' && m.education ? `${t.student} (${educationLabel(m.education, language)})` : null,
    m.is_pregnant && t.pregnant, m.is_widow && t.widow, m.disability && t.disability
  ].filter(Boolean).join(', ')

  return (
    <div className="bg-white rounded-2xl shadow-card overflow-hidden">
      <div className="px-4 py-3 border-b border-border-light flex items-center gap-3">
        <span className="w-9 h-9 rounded-lg bg-primary-orange/10 text-primary-orange flex items-center justify-center">
          <FileText size={18} />
        </span>
        <div className="flex-1 min-w-0">
          <p className="font-semibold text-text-dark leading-tight">{t.title}</p>
          <p className="text-xs text-text-muted">{t.subtitle}</p>
        </div>
        <span className="text-xs font-medium text-success flex items-center gap-1">
          <CheckCircle2 size={14} /> {done}/{required.length}
        </span>
      </div>
      <div className="h-1 bg-gray-100">
        <div className="h-1 bg-success transition-all duration-700" style={{ width: `${(done / required.length) * 100}%` }} />
      </div>

      <div className="p-2 space-y-3">
        <section>
          <p className="px-3 pt-1 text-[11px] font-semibold uppercase tracking-wide text-text-light">{t.location}</p>
          <Row label={t.state} value={placeName(loc, 'state', language)} fresh={isFresh('loc.state')} emptyText={t.empty} />
          <Row label={t.district} value={placeName(loc, 'district', language)} fresh={isFresh('loc.district')} emptyText={t.empty} />
          {loc.village && <Row label={t.village} value={placeName(loc, 'village', language)} fresh={isFresh('loc.village')} emptyText={t.empty} />}
          <Row label={t.area} value={loc.is_rural === true ? t.village : loc.is_rural === false ? t.city : null}
            fresh={isFresh('loc.is_rural')} emptyText={t.empty} />
        </section>

        <section>
          <p className="px-3 text-[11px] font-semibold uppercase tracking-wide text-text-light">{isStartup ? t.founder : t.family}</p>
          {members.length === 0 ? (
            <p className="px-3 py-2 text-sm text-text-light">{t.empty}</p>
          ) : (
            <div className="px-1 space-y-1">
              {members.map((m, i) => (
                <div key={i} className={`rounded-lg px-2 py-1.5 text-sm transition-colors duration-700 ${isFresh(`m${i}.`) ? 'bg-success/15' : 'bg-bg-light'}`}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-text-dark truncate">{m.name || t.rel[m.relationship] || '—'}</span>
                    <span className="text-xs text-text-muted shrink-0">
                      {[t.rel[m.relationship], m.age ? `${m.age}` : null, genderLabel(m.gender)].filter(Boolean).join(' · ')}
                    </span>
                  </div>
                  {(m.occupation || notes(m)) && (
                    <p className="text-xs text-text-muted">
                      {[m.occupation === 'student' && m.education ? null : occ[m.occupation], notes(m)].filter(Boolean).join(' · ')}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>

        {isStartup ? (
          <section>
            <p className="px-3 text-[11px] font-semibold uppercase tracking-wide text-text-light">{t.startup}</p>
            <Row label={t.sector} value={st.sector ? st.sector.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()) : null}
              fresh={isFresh('st.sector')} emptyText={t.empty} />
            <Row label={t.stage} value={st.entity_type ? st.entity_type.replace(/_/g, ' ').toUpperCase() : null}
              fresh={isFresh('st.entity_type')} emptyText={t.empty} />
            <Row label={t.dpiit} value={yesNo(st.dpiit_registered)} fresh={isFresh('st.dpiit_registered')} emptyText={t.empty} />
            <Row label={t.udyam} value={yesNo(st.udyam_registered)} fresh={isFresh('st.udyam_registered')} emptyText={t.empty} />
            <Row label={t.years} value={st.years_in_operation != null ? `${st.years_in_operation}` : null}
              fresh={isFresh('st.years_in_operation')} emptyText={t.empty} />
            <Row label={t.turnover} value={st.annual_turnover != null ? formatRupees(st.annual_turnover) : null}
              fresh={isFresh('st.annual_turnover')} emptyText={t.empty} />
            {Object.keys(docs).length > 0 && (
              <Row label={t.docs} value={[docs.udyam_number, docs.dpiit_number, docs.pan_masked, docs.aadhaar_masked].filter(Boolean).join(', ')}
                fresh={false} emptyText={t.empty} />
            )}
          </section>
        ) : (
          <section>
            <p className="px-3 text-[11px] font-semibold uppercase tracking-wide text-text-light">{t.household}</p>
            <Row label={t.income} value={hh.total_annual_income != null ? formatRupees(hh.total_annual_income) : null}
              fresh={isFresh('hh.total_annual_income')} emptyText={t.empty} />
            <Row label={t.land} value={hh.land_acres != null ? (hh.land_acres ? `${hh.land_acres} ${t.acres}` : t.none) : null}
              fresh={isFresh('hh.land_acres')} emptyText={t.empty} />
            <Row label={t.ration} value={rationLabel(hh.ration_card_type, language)}
              fresh={isFresh('hh.ration_card_type')} emptyText={t.empty} />
            <Row label={t.house} value={house[hh.housing_type] || hh.housing_type} fresh={isFresh('hh.housing_type')} emptyText={t.empty} />
            <Row label={t.category} value={casteLabel(hh.caste_category, language)}
              fresh={isFresh('hh.caste_category')} emptyText={t.empty} />
            <Row label={t.bank} value={yesNo(hh.has_bank_account)} fresh={isFresh('hh.has_bank_account')} emptyText={t.empty} />
          </section>
        )}
      </div>
    </div>
  )
}

export default LiveForm
