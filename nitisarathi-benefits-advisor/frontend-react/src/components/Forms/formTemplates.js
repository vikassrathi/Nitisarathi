/**
 * Builds pre-filled application forms from the spoken family profile.
 * Labels are bilingual (English / हिन्दी), like Indian government forms, and the
 * fields follow the scheme's own application (nominee for insurance, land for
 * PM-KISAN, student details for scholarships...).
 * Sensitive numbers (Aadhaar, bank account, mobile) are left blank on purpose:
 * they are filled at the CSC, never collected by voice.
 */
import { formatRupees } from '../../utils/format'
import { casteLabel, rationLabel, educationLabel, placeName } from '../../utils/i18n'

const TO_FILL = { blank: true }

const OCC = {
  farmer: 'Farmer / किसान', agricultural_laborer: 'Farm labourer / खेत मज़दूर', laborer: 'Labourer / मज़दूर',
  street_vendor: 'Street vendor / रेहड़ी-पटरी', artisan: 'Artisan / कारीगर', domestic_worker: 'Domestic worker / घरेलू कामगार',
  self_employed: 'Self-employed / स्व-रोज़गार', employed: 'Employed / नौकरी', student: 'Student / विद्यार्थी',
  homemaker: 'Homemaker / गृहिणी', unemployed: 'Unemployed / बेरोज़गार', retired: 'Retired / सेवानिवृत्त', other: 'Other / अन्य'
}
const REL = { self: 'Self / स्वयं', spouse: 'Spouse / पति-पत्नी', child: 'Child / संतान', parent: 'Parent / माता-पिता',
  sibling: 'Sibling / भाई-बहन', grandparent: 'Grandparent / दादा-दादी', grandchild: 'Grandchild / पोता-पोती',
  in_law: 'In-law / बहू-दामाद', other: 'Other / अन्य' }
const REL_GENDER = {
  spouse: { male: 'Husband / पति', female: 'Wife / पत्नी' }, child: { male: 'Son / पुत्र', female: 'Daughter / पुत्री' },
  parent: { male: 'Father / पिता', female: 'Mother / माता' }, sibling: { male: 'Brother / भाई', female: 'Sister / बहन' }
}
const GENDER = { male: 'Male / पुरुष', female: 'Female / महिला' }
const HOUSE = { kutcha: 'Kutcha / कच्चा', semi_pucca: 'Semi-pucca / अर्ध-पक्का', pucca: 'Pucca / पक्का', homeless: 'Houseless / बेघर' }

const yesNo = (v) => (v === true ? 'Yes / हाँ' : v === false ? 'No / नहीं' : null)
const both = (en, hi) => (en && hi && en !== hi ? `${en} / ${hi}` : en || hi || null)
const relation = (m) => REL_GENDER[m?.relationship]?.[m?.gender] || REL[m?.relationship] || ''
const num = (v) => (v === undefined || v === null || v === '' ? null : Number(v))

function head(profile) {
  const members = profile?.family_members || []
  return members.find((m) => m.relationship === 'self') || members[0] || {}
}
function spouseOf(profile) {
  return (profile?.family_members || []).find((m) => m.relationship === 'spouse')
}

/** Father's / husband's name, as every government form asks: known for a wife (her husband), else blank. */
function guardianName(person, profile) {
  const h = head(profile)
  if (person?.relationship === 'spouse' && person?.gender === 'female' && h.gender === 'male') return h.name || TO_FILL
  if (person?.relationship === 'self' && person?.gender === 'female') return spouseOf(profile)?.name || TO_FILL
  if (person?.relationship === 'child') return h.gender === 'male' ? h.name || TO_FILL : spouseOf(profile)?.name || TO_FILL
  return TO_FILL
}

function personFields(person, profile) {
  return [
    ['Name of applicant / आवेदक का नाम', person.name],
    ["Father's / Husband's name / पिता / पति का नाम", guardianName(person, profile)],
    ['Age / उम्र', num(person.age) != null ? `${person.age} years / वर्ष` : null],
    ['Gender / लिंग', GENDER[person.gender]],
    ['Occupation / व्यवसाय', OCC[person.occupation]],
    ['Social category / सामाजिक वर्ग',
      profile?.household?.caste_category === 'UNKNOWN' ? null
        : both(casteLabel(profile?.household?.caste_category, 'en'), casteLabel(profile?.household?.caste_category, 'hi'))],
    ['Aadhaar number / आधार संख्या', TO_FILL],
    ['Mobile number / मोबाइल नंबर', TO_FILL]
  ]
}

function applicantSection(profile, person) {
  return { title: 'Applicant details / आवेदक का विवरण', photo: true, fields: personFields(person || head(profile), profile) }
}

function addressSection(profile) {
  const loc = profile?.location || {}
  return {
    title: 'Address / पता',
    fields: [
      ['Village / Town / गाँव / शहर', loc.village ? both(loc.village, placeName(loc, 'village', 'hi')) : TO_FILL],
      ['Gram Panchayat / Ward / ग्राम पंचायत / वार्ड', TO_FILL],
      ['Block / Tehsil / ब्लॉक / तहसील', TO_FILL],
      ['District / ज़िला', both(loc.district, placeName(loc, 'district', 'hi'))],
      ['State / राज्य', both(loc.state, placeName(loc, 'state', 'hi'))],
      ['Area / क्षेत्र', loc.is_rural === true ? 'Rural / ग्रामीण' : loc.is_rural === false ? 'Urban / शहरी' : null],
      ['PIN code / पिन कोड', TO_FILL]
    ]
  }
}

function familyTable(profile, filter = () => true) {
  return {
    title: 'Family members / परिवार के सदस्य',
    table: {
      columns: ['S.No. / क्र.', 'Name / नाम', 'Relation / रिश्ता', 'Age / उम्र', 'Gender / लिंग', 'Occupation / व्यवसाय', 'Aadhaar / आधार'],
      rows: (profile?.family_members || []).filter(filter).map((m, i) => [
        i + 1, m.name || '', relation(m), m.age ?? '', GENDER[m.gender] || '',
        m.occupation === 'student' && m.education ? `Student / विद्यार्थी (${educationLabel(m.education, 'hi')})` : OCC[m.occupation] || '',
        ''
      ])
    }
  }
}

function economicSection(profile) {
  const hh = profile?.household || {}
  return {
    title: 'Economic details / आर्थिक विवरण',
    fields: [
      ['Annual family income / वार्षिक पारिवारिक आय', hh.total_annual_income != null ? formatRupees(hh.total_annual_income) : null],
      ['Agricultural land / कृषि भूमि', hh.land_acres != null ? `${hh.land_acres} acres / एकड़` : null],
      ['Ration card type / राशन कार्ड का प्रकार', both(rationLabel(hh.ration_card_type, 'en'), rationLabel(hh.ration_card_type, 'hi'))],
      ['Ration card number / राशन कार्ड संख्या', hh.ration_card_type && hh.ration_card_type !== 'None' ? TO_FILL : null],
      ['House type / मकान का प्रकार', HOUSE[hh.housing_type]],
      ['Has bank account / बैंक खाता है', yesNo(hh.has_bank_account)]
    ]
  }
}

function bankSection(person) {
  return {
    title: 'Bank details for DBT / बैंक विवरण (सीधे खाते में लाभ हेतु)',
    fields: [
      ['Account holder name / खाताधारक का नाम', person?.name || TO_FILL],
      ['Bank name & branch / बैंक का नाम व शाखा', TO_FILL],
      ['Bank account number / खाता संख्या', TO_FILL],
      ['IFSC code / IFSC कोड', TO_FILL],
      ['Aadhaar seeded with account / खाता आधार से जुड़ा है', TO_FILL]
    ]
  }
}

/** Insurance and pension schemes ask for a nominee: the spouse when there is one. */
function nomineeSection(person, profile) {
  const members = profile?.family_members || []
  const nominee = person?.relationship === 'self' ? spouseOf(profile)
    : person?.relationship === 'spouse' ? head(profile) : members.find((m) => m !== person && (m.age || 0) >= 18)
  return {
    title: 'Nominee details / नामांकित व्यक्ति (नॉमिनी) का विवरण',
    fields: [
      ['Nominee name / नॉमिनी का नाम', nominee?.name || TO_FILL],
      ['Relationship with applicant / आवेदक से रिश्ता', nominee ? (person?.relationship === 'self' ? relation(nominee) : 'Spouse / पति-पत्नी') : TO_FILL],
      ['Nominee age / नॉमिनी की उम्र', nominee?.age ?? TO_FILL],
      ['Guardian (if nominee is minor) / अभिभावक (नॉमिनी नाबालिग हो तो)', nominee && Number(nominee.age) < 18 ? TO_FILL : 'Not applicable / लागू नहीं']
    ]
  }
}

function membersNamed(scheme, profile) {
  const names = scheme?.qualifying_member_names || []
  const idx = (scheme?.qualifying_members || []).map(Number)
  const members = profile?.family_members || []
  const byIndex = idx.map((i) => members[i]).filter(Boolean)
  return byIndex.length ? byIndex : members.filter((m) => names.includes(m.name))
}

/** The person the form is for: the qualifying member (head of family preferred). */
function beneficiary(scheme, profile) {
  const people = membersNamed(scheme, profile)
  return people.find((m) => m.relationship === 'self') || people[0] || head(profile)
}

function maternity(s, p) {
  const mother = (p?.family_members || []).find((m) => m.is_pregnant) || membersNamed(s, p)[0] || {}
  const husband = mother.relationship === 'spouse' ? head(p) : spouseOf(p)
  return {
    title: 'Pregnancy details / गर्भावस्था का विवरण',
    fields: [
      ['Name of pregnant woman / गर्भवती महिला का नाम', mother.name],
      ['Age / उम्र', mother.age],
      ["Husband's name / पति का नाम", husband?.name || TO_FILL],
      ['Last menstrual period (LMP) date / अंतिम माहवारी की तिथि', TO_FILL],
      ['MCP card / ANC registration no. / MCP कार्ड संख्या', TO_FILL],
      ['Registered at (Anganwadi / health centre) / पंजीकरण स्थान', TO_FILL],
      ['Expected date of delivery / प्रसव की संभावित तिथि', TO_FILL],
      ['Number of living children / जीवित बच्चों की संख्या',
        (p?.family_members || []).filter((m) => m.relationship === 'child').length || '0']
    ]
  }
}

function studentSection(s, p) {
  const students = membersNamed(s, p).filter((m) => m.occupation === 'student' || m.is_student)
  return {
    title: 'Student details / विद्यार्थी का विवरण',
    table: {
      columns: ['Name / नाम', 'Age / उम्र', 'Class / कक्षा', 'School / college name / विद्यालय', 'Roll no. / अनुक्रमांक'],
      rows: (students.length ? students : membersNamed(s, p)).map((m) => [
        m.name || relation(m), m.age ?? '', educationLabel(m.education, 'hi') || '', '', ''
      ])
    }
  }
}

function landSection(p, extra = []) {
  const acres = Number(p?.household?.land_acres) || 0
  const hectares = Math.round(acres * 0.4047 * 100) / 100
  return {
    title: 'Land details / भूमि विवरण',
    fields: [
      ['Land owner / भूस्वामी', head(p).name],
      ['Total cultivable land / कुल कृषि भूमि', `${acres} acres (${hectares} ha) / ${acres} एकड़`],
      ['Farmer category / किसान श्रेणी', hectares <= 1 ? 'Marginal (≤1 ha) / सीमांत' : hectares <= 2 ? 'Small (1–2 ha) / लघु' : 'Other / अन्य'],
      ['Khasra / Survey no. / खसरा संख्या', TO_FILL],
      ['Khata / Khatauni no. / खाता / खतौनी संख्या', TO_FILL],
      ...extra
    ]
  }
}

// Scheme-specific sections, keyed by scheme id. Each returns [sections, person the form is for].
const SPECIFIC = {
  'AGRI-001': (s, p) => [[landSection(p), bankSection(head(p))], head(p)],
  'AGRI-002': (s, p) => [[landSection(p, [
    ['Crops grown / बोई जाने वाली फ़सलें', TO_FILL],
    ['Loan amount requested / माँगी गई ऋण राशि', TO_FILL]
  ]), bankSection(head(p))], head(p)],
  'AGRI-003': (s, p) => [[landSection(p, [
    ['Crop & season (Kharif / Rabi) / फ़सल व मौसम', TO_FILL],
    ['Area sown / बोया गया क्षेत्रफल', TO_FILL]
  ]), bankSection(head(p))], head(p)],
  'AGRI-005': (s, p) => [[landSection(p), {
    title: 'Pension contribution / पेंशन अंशदान',
    fields: [['Monthly contribution (as per age) / मासिक अंशदान (उम्र के अनुसार)', TO_FILL],
      ['Auto-debit consent / खाते से स्वतः कटौती की सहमति', 'Yes / हाँ']]
  }, nomineeSection(head(p), p), bankSection(head(p))], head(p)],
  'HOUSING-001': (s, p) => [[{
    title: 'Housing details / आवास विवरण',
    fields: [
      ['Present house / वर्तमान मकान', HOUSE[p?.household?.housing_type]],
      ['Owns a pucca house anywhere / कहीं पक्का मकान है', 'No / नहीं'],
      ['Ration card / राशन कार्ड', both(rationLabel(p?.household?.ration_card_type, 'en'), rationLabel(p?.household?.ration_card_type, 'hi'))],
      ['Woman co-owner (if any) / सह-स्वामी महिला', spouseOf(p)?.gender === 'female' ? spouseOf(p)?.name : TO_FILL],
      ['Awaas+ / SECC ID', TO_FILL],
      ['Land for house (own / allotted) / मकान हेतु भूमि', TO_FILL]
    ]
  }, familyTable(p), bankSection(head(p))], head(p)],
  'PENSION-001': (s, p) => {
    const b = beneficiary(s, p)
    return [[{ title: 'Pension details / पेंशन विवरण', fields: [['Pension type / पेंशन प्रकार', 'Old age (IGNOAPS) / वृद्धावस्था'], ['Age proof / आयु प्रमाण', TO_FILL]] }, bankSection(b)], b]
  },
  'PENSION-002': (s, p) => {
    const b = beneficiary(s, p)
    return [[{ title: 'Pension details / पेंशन विवरण', fields: [
      ['Pension type / पेंशन प्रकार', 'Widow (IGNWPS) / विधवा'],
      ['Marital status / वैवाहिक स्थिति', 'Widow / विधवा'],
      ["Husband's death certificate no. / पति का मृत्यु प्रमाण पत्र संख्या", TO_FILL]
    ] }, bankSection(b)], b]
  },
  'PENSION-003': (s, p) => {
    const b = beneficiary(s, p)
    return [[{ title: 'Pension details / पेंशन विवरण', fields: [
      ['Pension type / पेंशन प्रकार', 'Disability (IGNDPS) / दिव्यांग'],
      ['Disability % / दिव्यांगता प्रतिशत', b.disability_percentage ? `${b.disability_percentage}%` : TO_FILL],
      ['UDID / disability certificate no. / UDID संख्या', TO_FILL]
    ] }, bankSection(b)], b]
  },
  'HEALTH-002': (s, p) => {
    const mother = (p?.family_members || []).find((m) => m.is_pregnant) || beneficiary(s, p)
    return [[maternity(s, p), bankSection(mother)], mother]
  },
  'HEALTH-003': (s, p) => {
    const mother = (p?.family_members || []).find((m) => m.is_pregnant) || beneficiary(s, p)
    return [[maternity(s, p), bankSection(mother)], mother]
  },
  'HEALTH-001': (s, p) => [[{
    title: 'Ayushman card / आयुष्मान कार्ड',
    fields: [['Ration card / राशन कार्ड', both(rationLabel(p?.household?.ration_card_type, 'en'), rationLabel(p?.household?.ration_card_type, 'hi'))],
      ['PM-JAY family ID (if any) / परिवार आईडी', TO_FILL]]
  }, familyTable(p)], head(p)],
  'FOOD-001': (s, p) => [[economicSection(p), familyTable(p)], head(p)],
  'EMPLOY-002': (s, p) => [[{
    title: 'Job card: adult members willing to work / जॉब कार्ड: काम करने के इच्छुक वयस्क सदस्य',
    table: {
      columns: ['Name / नाम', 'Age / उम्र', 'Gender / लिंग', 'Willing to work / काम के इच्छुक'],
      rows: (p?.family_members || []).filter((m) => (Number(m.age) || 0) >= 18).map((m) => [m.name || relation(m), m.age ?? '', GENDER[m.gender] || '', 'Yes / हाँ'])
    }
  }, bankSection(head(p))], head(p)],
  'EDU-001': (s, p) => [[studentSection(s, p), economicSection(p), bankSection(beneficiary(s, p))], head(p)],
  'EDU-002': (s, p) => [[studentSection(s, p), economicSection(p), bankSection(beneficiary(s, p))], head(p)],
  'EDU-003': (s, p) => [[studentSection(s, p), economicSection(p), bankSection(beneficiary(s, p))], head(p)]
}
// Insurance and pension: the person, a nominee and auto-debit from their account
for (const id of ['SOCIAL-001', 'SOCIAL-002', 'SOCIAL-003', 'SOCIAL-004']) {
  SPECIFIC[id] = (s, p) => {
    const b = beneficiary(s, p)
    return [[{
      title: 'Consent / सहमति',
      fields: [['Auto-debit of premium / contribution from my account / मेरे खाते से प्रीमियम/अंशदान की स्वतः कटौती', 'Yes, I agree / हाँ, सहमत']]
    }, nomineeSection(b, p), bankSection(b)], b]
  }
}

function documentsList(scheme) {
  return (scheme?.documents_required || []).map((d) => {
    if (typeof d === 'string') return d
    return both(d.description || d.name || d.doc_type, d.description_hi)
  })
}

/** All forms for a completed check. */
export function buildForms(results) {
  const profile = results?.profile || {}
  const schemes = results?.final_schemes || []
  const h = head(profile)

  const forms = [{
    id: 'family',
    short: 'Family',
    title: 'Family details sheet',
    titleHi: 'परिवार विवरण पत्र',
    department: 'Common details for all applications',
    departmentHi: 'सभी आवेदनों के लिए साझा विवरण',
    sections: [applicantSection(profile), addressSection(profile), familyTable(profile), economicSection(profile)],
    documents: [...new Set(schemes.flatMap(documentsList))].slice(0, 16)
  }]

  for (const s of schemes) {
    const specific = SPECIFIC[s.scheme_id]
    const [sections, person] = specific ? specific(s, profile) : [[economicSection(profile)], beneficiary(s, profile)]
    const short = s.scheme_name
    forms.push({
      id: s.scheme_id,
      short,
      title: `${s.full_name || short}${s.full_name ? ` (${short})` : ''}`,
      titleHi: `${s.name_hi || short} (${short})`,
      listHi: s.name_hi || short,
      department: s.ministry || 'Government of India',
      departmentHi: s.ministry_hi || 'भारत सरकार',
      sections: [applicantSection(profile, person), addressSection(profile), ...sections],
      documents: documentsList(s),
      applicant: person?.name || h.name
    })
  }
  return forms
}
