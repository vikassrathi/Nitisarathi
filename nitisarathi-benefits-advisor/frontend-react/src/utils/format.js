/**
 * Display helpers: turn raw data values (one_time, as_needed, future_pension)
 * into readable labels, and format rupee amounts.
 */

export function humanize(value) {
  if (value === null || value === undefined) return ''
  return String(value)
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/^\w/, (c) => c.toUpperCase())
}

const FREQUENCIES = {
  monthly: 'Monthly',
  yearly: 'Yearly',
  annual: 'Yearly',
  quarterly: 'Quarterly',
  one_time: 'One-time',
  'one-time': 'One-time',
  lump_sum: 'One-time',
  as_needed: 'As needed',
  seasonal: 'Per season',
  once_every_3_years: 'Every 3 years'
}

export function formatFrequency(frequency) {
  if (!frequency) return ''
  return FREQUENCIES[String(frequency).toLowerCase()] || humanize(frequency)
}

const BENEFIT_TYPES = {
  recurring_cash: 'Cash',
  one_time_cash: 'One-time cash',
  pension: 'Pension',
  future_pension: 'Pension from age 60',
  insurance: 'Insurance cover',
  loan: 'Loan',
  grant: 'Grant',
  subsidy: 'Subsidy',
  scholarship: 'Scholarship',
  in_kind: 'In-kind support',
  savings: 'Savings scheme',
  employment: 'Guaranteed work',
  registration: 'Free registration',
  account: 'Bank account',
  food: 'Free ration'
}

export function formatBenefitType(type) {
  if (!type) return ''
  return BENEFIT_TYPES[String(type).toLowerCase()] || humanize(type)
}

/** Exclusions are either names ("income_tax_payer") or rule objects. */
export function formatExclusion(exclusion) {
  if (typeof exclusion === 'string') return humanize(exclusion)
  if (exclusion && typeof exclusion === 'object') {
    const field = humanize(String(exclusion.field || '').split('.').pop())
    return `${field} is ${humanize(exclusion.value)}`
  }
  return ''
}

/** Compact Indian format: 1.2L, 15K, 1.5Cr */
export function formatRupeesShort(amount) {
  const value = Number(amount) || 0
  if (value >= 10000000) return `${+(value / 10000000).toFixed(1)}Cr`
  if (value >= 100000) return `${+(value / 100000).toFixed(1)}L`
  if (value >= 1000) return `${+(value / 1000).toFixed(0)}K`
  return value.toLocaleString('en-IN')
}

export function formatRupees(amount) {
  return `₹${(Number(amount) || 0).toLocaleString('en-IN')}`
}
