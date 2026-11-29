/**
 * Shared Hindi/English labels for data values (schemes, categories, ration cards...).
 * Rule: with Hindi selected, a rural user should not need to read any English.
 */
import { formatFrequency, formatBenefitType } from './format'

export const pick = (language, en, hi) => (language === 'hi' ? (hi ?? en) : en)

/** "प्रधानमंत्री मातृ वंदना योजना (PMMVY)" in Hindi; "Pradhan Mantri Matru Vandana Yojana (PMMVY)" in English. */
export function schemeTitle(scheme, language) {
  if (!scheme) return ''
  const short = scheme.scheme_name || scheme.name || scheme.schemeName || scheme.scheme_id || ''
  const full = language === 'hi' ? scheme.name_hi : scheme.full_name
  if (!full || full === short) return short
  return `${full} (${short})`
}

/** Just the full name (no acronym), for headings with the acronym shown separately. */
export function schemeFullName(scheme, language) {
  if (!scheme) return ''
  const short = scheme.scheme_name || scheme.name || ''
  return (language === 'hi' ? scheme.name_hi : scheme.full_name) || short
}

const CATEGORIES = {
  hi: { agriculture: 'खेती-किसानी', health: 'स्वास्थ्य', education: 'शिक्षा', pension: 'पेंशन', women: 'महिलाएँ',
    housing: 'आवास', employment: 'रोज़गार', social_security: 'सामाजिक सुरक्षा', food: 'राशन', finance: 'बैंक और बचत',
    general: 'सामान्य' },
  en: { agriculture: 'Agriculture', health: 'Health', education: 'Education', pension: 'Pension', women: 'Women',
    housing: 'Housing', employment: 'Employment', social_security: 'Social security', food: 'Food', finance: 'Finance',
    general: 'General' }
}
export const categoryLabel = (category, language) =>
  (CATEGORIES[language] || CATEGORIES.en)[category] || CATEGORIES.en[category] || category || ''

const FREQ_HI = { monthly: 'हर महीने', yearly: 'हर साल', annual: 'हर साल', quarterly: 'हर तीन महीने', one_time: 'एक बार',
  'one-time': 'एक बार', lump_sum: 'एक बार', as_needed: 'ज़रूरत पड़ने पर', seasonal: 'हर फ़सल मौसम', once_every_3_years: 'हर 3 साल' }
export const frequencyLabel = (f, language) =>
  language === 'hi' ? (FREQ_HI[String(f || '').toLowerCase()] || '') : formatFrequency(f)

const TYPE_HI = { recurring_cash: 'नकद राशि', one_time_cash: 'एक बार नकद', pension: 'पेंशन', future_pension: '60 साल के बाद पेंशन',
  insurance: 'बीमा कवर', loan: 'ऋण (लोन)', grant: 'अनुदान', subsidy: 'छूट (सब्सिडी)', scholarship: 'छात्रवृत्ति',
  in_kind: 'सामान के रूप में मदद', savings: 'बचत योजना', employment: 'गारंटी वाला काम', registration: 'मुफ़्त पंजीकरण',
  account: 'बैंक खाता', food: 'मुफ़्त राशन' }
export const benefitTypeLabel = (t, language) =>
  language === 'hi' ? (TYPE_HI[String(t || '').toLowerCase()] || '') : formatBenefitType(t)

const RATION = { hi: { BPL: 'बीपीएल (गरीबी रेखा से नीचे)', APL: 'एपीएल', Antyodaya: 'अंत्योदय', None: 'नहीं है' },
  en: { BPL: 'BPL', APL: 'APL', Antyodaya: 'Antyodaya (AAY)', None: 'None' } }
export const rationLabel = (v, language) => (v ? (RATION[language] || RATION.en)[v] || v : null)

const CASTE = { hi: { SC: 'अनुसूचित जाति', ST: 'अनुसूचित जनजाति', OBC: 'अन्य पिछड़ा वर्ग', GENERAL: 'सामान्य', EBC: 'अति पिछड़ा वर्ग', UNKNOWN: 'नहीं बताया' },
  en: { SC: 'SC', ST: 'ST', OBC: 'OBC', GENERAL: 'General', EBC: 'EBC', UNKNOWN: 'Not given' } }
export const casteLabel = (v, language) => (v ? (CASTE[language] || CASTE.en)[v] || v : null)

const EDUCATION = { hi: { elementary: 'कक्षा 1–8', secondary: 'कक्षा 9–10', higher_secondary: 'कक्षा 11–12', graduate: 'कॉलेज', postgraduate: 'स्नातकोत्तर' },
  en: { elementary: 'class 1–8', secondary: 'class 9–10', higher_secondary: 'class 11–12', graduate: 'college', postgraduate: 'post-graduate' } }
export const educationLabel = (v, language) => (v ? (EDUCATION[language] || EDUCATION.en)[v] || v : null)

const STATES_HI = {
  'Andhra Pradesh': 'आंध्र प्रदेश', 'Arunachal Pradesh': 'अरुणाचल प्रदेश', Assam: 'असम', Bihar: 'बिहार', Chhattisgarh: 'छत्तीसगढ़',
  Goa: 'गोवा', Gujarat: 'गुजरात', Haryana: 'हरियाणा', 'Himachal Pradesh': 'हिमाचल प्रदेश', Jharkhand: 'झारखंड',
  Karnataka: 'कर्नाटक', Kerala: 'केरल', 'Madhya Pradesh': 'मध्य प्रदेश', Maharashtra: 'महाराष्ट्र', Manipur: 'मणिपुर',
  Meghalaya: 'मेघालय', Mizoram: 'मिज़ोरम', Nagaland: 'नागालैंड', Odisha: 'ओडिशा', Punjab: 'पंजाब', Rajasthan: 'राजस्थान',
  Sikkim: 'सिक्किम', 'Tamil Nadu': 'तमिलनाडु', Telangana: 'तेलंगाना', Tripura: 'त्रिपुरा', 'Uttar Pradesh': 'उत्तर प्रदेश',
  Uttarakhand: 'उत्तराखंड', 'West Bengal': 'पश्चिम बंगाल', Delhi: 'दिल्ली', 'Jammu And Kashmir': 'जम्मू और कश्मीर',
  'Jammu and Kashmir': 'जम्मू और कश्मीर', Ladakh: 'लद्दाख', Puducherry: 'पुडुचेरी', Chandigarh: 'चंडीगढ़'
}
/** Place names: Devanagari spelling (from the speech understanding) when Hindi is selected. */
export function placeName(location, key, language) {
  const value = location?.[key]
  if (language !== 'hi' || !value) return value
  return location?.[`${key}_hi`] || (key === 'state' ? STATES_HI[value] : null) || value
}

/** Text that may come from the server in two languages (`field` / `field_hi`). */
export const localized = (obj, field, language) =>
  (language === 'hi' ? obj?.[`${field}_hi`] : null) || obj?.[field]
