/**
 * Recent eligibility checks, kept only in this browser (never shared between users).
 */
const KEY = 'ns-recent-checks'
const MAX = 8

export function getRecentChecks() {
  try {
    return JSON.parse(localStorage.getItem(KEY) || '[]')
  } catch {
    return []
  }
}

export function saveRecentCheck(check) {
  try {
    const rest = getRecentChecks().filter((c) => c.id !== check.id)
    localStorage.setItem(KEY, JSON.stringify([check, ...rest].slice(0, MAX)))
    window.dispatchEvent(new Event('ns-recent-checks'))
  } catch {
    // storage unavailable (private mode): recents are just not remembered
  }
}

/**
 * The family details from the last finished check (this browser only), so
 * "Check my eligibility" asks only what's missing instead of starting over.
 */
const PROFILE_KEY = 'ns-last-profile'

export function saveLastProfile(profile) {
  try {
    if (profile?.family_members?.length) localStorage.setItem(PROFILE_KEY, JSON.stringify(profile))
  } catch {
    // storage unavailable: the next check simply starts from the beginning
  }
}

export function getLastProfile() {
  try {
    return JSON.parse(localStorage.getItem(PROFILE_KEY) || 'null')
  } catch {
    return null
  }
}
