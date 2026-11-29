import { useState } from 'react'
import { NavLink } from 'react-router-dom'
import { Mic, Grid, Newspaper, Bookmark, User, LogOut, ChevronDown, Menu, MessageCircle } from 'lucide-react'
import { useAuth } from '../../contexts/AuthContext'
import LoginModal from '../Auth/LoginModal'

export const navItems = [
  { path: '/', label: { en: 'Speak', hi: 'बोलिए' }, icon: Mic },
  { path: '/browse', label: { en: 'Browse schemes', hi: 'योजनाएँ' }, icon: Grid },
  { path: '/news', label: { en: 'News', hi: 'समाचार' }, icon: Newspaper },
  { path: '/saved', label: { en: 'Saved', hi: 'सहेजी गई' }, icon: Bookmark },
  { path: '/profile', label: { en: 'My profile', hi: 'मेरी प्रोफ़ाइल' }, icon: User }
]
const L = {
  en: { more: 'More Indian languages: coming soon', offline: 'Offline demo · AI key not set', logout: 'Logout', profile: 'My profile', login: 'Login', signup: 'Sign up' },
  hi: { more: 'और भारतीय भाषाएँ: जल्द आ रही हैं', offline: 'ऑफ़लाइन डेमो · AI कुंजी नहीं', logout: 'लॉग आउट', profile: 'मेरी प्रोफ़ाइल', login: 'लॉग इन', signup: 'साइन अप' }
}

const languages = [
  { code: 'hi', label: 'हिन्दी', short: 'हि' },
  { code: 'en', label: 'English', short: 'EN' }
]

// Shown as "coming soon": the voice pipeline is built per language
const comingSoon = ['मराठी', 'বাংলা', 'தமிழ்', 'తెలుగు', 'ગુજરાતી', 'ಕನ್ನಡ', 'മലയാളം', 'ਪੰਜਾਬੀ', 'ଓଡ଼ିଆ', 'অসমীয়া', 'اردو']

function Navbar({ appStatus, language, onLanguageChange, onMenuClick, onWhatsAppClick }) {
  const l = L[language] || L.en
  const { user, isAuthenticated, logout, loading } = useAuth()
  const [showLoginModal, setShowLoginModal] = useState(false)
  const [authMode, setAuthMode] = useState('login')
  const [showUserMenu, setShowUserMenu] = useState(false)
  const [showLanguages, setShowLanguages] = useState(false)

  const handleLoginClick = () => {
    setAuthMode('login')
    setShowLoginModal(true)
  }

  const handleSignupClick = () => {
    setAuthMode('signup')
    setShowLoginModal(true)
  }

  const handleLogout = async () => {
    await logout()
    setShowUserMenu(false)
  }

  return (
    <>
      <nav className="bg-white shadow-navbar sticky top-0 z-50">
        <div className="px-3 sm:px-6 h-16 flex items-center justify-between gap-2">
          {/* Menu + Logo */}
          <div className="flex items-center gap-2 sm:gap-3 min-w-0">
            <button
              onClick={onMenuClick}
              className="lg:hidden p-2 -ml-1 rounded-lg hover:bg-gray-100"
              aria-label="Open menu"
            >
              <Menu size={20} className="text-text-dark" />
            </button>
            <div
              className="flex items-center gap-2 sm:gap-3 cursor-pointer min-w-0"
              onClick={() => window.location.reload()}
            >
              <div className="w-9 h-9 sm:w-10 sm:h-10 bg-primary-orange rounded-full flex items-center justify-center shrink-0">
                <span className="text-white font-bold text-lg">N</span>
              </div>
              <span className="hidden sm:inline text-xl font-semibold text-text-dark">NitiSarathi</span>
            </div>
            {appStatus && !appStatus.llm_enabled && (
              <span
                className="hidden md:inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-gray-100 text-text-muted"
                title="Running without API keys: rule-based answers and browser voice"
              >
                {l.offline}
              </span>
            )}
          </div>

          {/* Navigation Tabs */}
          <div className="hidden md:flex items-center gap-1">
            {navItems.map(({ path, label, icon: Icon }) => (
              <NavLink
                key={path}
                to={path}
                className={({ isActive }) =>
                  `flex items-center gap-2 px-4 py-2 rounded-lg transition-colors duration-200 ${
                    isActive
                      ? 'bg-primary-orange/10 text-primary-orange font-medium'
                      : 'text-text-muted hover:bg-gray-100'
                  }`
                }
              >
                <Icon size={18} />
                <span className="text-sm hidden xl:inline">{label[language] || label.en}</span>
              </NavLink>
            ))}
          </div>

          {/* Language + WhatsApp + Auth Section */}
          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <div className="flex rounded-lg bg-gray-100 p-0.5" role="group" aria-label="Language">
              {languages.map(({ code, label, short }) => (
                <button
                  key={code}
                  onClick={() => onLanguageChange(code)}
                  title={label}
                  className={`px-2 sm:px-2.5 py-1 rounded-md text-xs sm:text-sm font-medium transition-colors ${
                    language === code ? 'bg-white text-primary-orange shadow-sm' : 'text-text-muted hover:text-text-dark'
                  }`}
                >
                  <span className="sm:hidden">{short}</span>
                  <span className="hidden sm:inline">{label}</span>
                </button>
              ))}
              <div className="relative">
                <button
                  onClick={() => setShowLanguages(!showLanguages)}
                  title="More languages"
                  className="px-2 py-1 rounded-md text-xs sm:text-sm text-text-muted hover:text-text-dark"
                >
                  +
                </button>
                {showLanguages && (
                  <>
                    <div className="fixed inset-0 z-10" onClick={() => setShowLanguages(false)} />
                    <div className="absolute right-0 mt-2 w-56 bg-white rounded-xl shadow-lg border z-20 p-3">
                      <p className="text-xs font-semibold text-text-dark mb-2">{l.more}</p>
                      <div className="flex flex-wrap gap-1.5">
                        {comingSoon.map((name) => (
                          <span key={name} className="rounded-full bg-gray-100 px-2 py-0.5 text-xs text-text-muted">{name}</span>
                        ))}
                      </div>
                    </div>
                  </>
                )}
              </div>
            </div>
            <button
              onClick={onWhatsAppClick}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#25D366] hover:bg-[#1ebe57] text-white text-sm font-medium px-3 py-2 transition-colors"
              title="NitiSarathi on WhatsApp"
            >
              <MessageCircle size={16} />
              <span className="hidden sm:inline">WhatsApp</span>
            </button>
            {loading ? (
              <div className="w-24 h-8 bg-gray-200 animate-pulse rounded-lg" />
            ) : isAuthenticated ? (
              /* User Menu */
              <div className="relative">
                <button
                  onClick={() => setShowUserMenu(!showUserMenu)}
                  className="flex items-center gap-2 px-3 py-2 rounded-lg hover:bg-gray-100 transition-colors"
                >
                  <div className="w-8 h-8 bg-primary-orange/20 rounded-full flex items-center justify-center">
                    <span className="text-primary-orange font-medium text-sm">
                      {user?.name?.charAt(0)?.toUpperCase() || 'U'}
                    </span>
                  </div>
                  <span className="text-sm font-medium text-text-dark max-w-[120px] truncate">
                    {user?.name || 'User'}
                  </span>
                  <ChevronDown size={16} className={`text-text-muted transition-transform ${showUserMenu ? 'rotate-180' : ''}`} />
                </button>

                {/* Dropdown Menu */}
                {showUserMenu && (
                  <>
                    <div
                      className="fixed inset-0 z-10"
                      onClick={() => setShowUserMenu(false)}
                    />
                    <div className="absolute right-0 mt-2 w-48 bg-white rounded-lg shadow-lg border z-20 py-1">
                      <div className="px-4 py-2 border-b">
                        <p className="text-sm font-medium text-text-dark truncate">{user?.name}</p>
                        <p className="text-xs text-text-muted truncate">{user?.email}</p>
                      </div>
                      <NavLink
                        to="/profile"
                        className="flex items-center gap-2 px-4 py-2 text-sm text-text-dark hover:bg-gray-50"
                        onClick={() => setShowUserMenu(false)}
                      >
                        <User size={16} />
                        <span>{l.profile}</span>
                      </NavLink>
                      <button
                        onClick={handleLogout}
                        className="flex items-center gap-2 w-full px-4 py-2 text-sm text-red-600 hover:bg-red-50"
                      >
                        <LogOut size={16} />
                        <span>{l.logout}</span>
                      </button>
                    </div>
                  </>
                )}
              </div>
            ) : (
              /* Auth Buttons */
              <>
                <button
                  onClick={handleLoginClick}
                  className="btn-ghost text-sm hidden sm:inline-flex"
                >
                  {l.login}
                </button>
                <button
                  onClick={handleSignupClick}
                  className="btn-primary text-sm hidden sm:inline-flex"
                >
                  {l.signup}
                </button>
              </>
            )}
          </div>
        </div>
      </nav>

      {/* Login Modal */}
      <LoginModal
        isOpen={showLoginModal}
        onClose={() => setShowLoginModal(false)}
        initialMode={authMode}
      />
    </>
  )
}

export default Navbar
