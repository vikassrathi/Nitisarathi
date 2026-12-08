import { Routes, Route, useLocation, useNavigate } from 'react-router-dom'
import { useState, useEffect } from 'react'
import { AuthProvider } from './contexts/AuthContext'
import Navbar from './components/Layout/Navbar'
import Sidebar from './components/Layout/Sidebar'
import WhatsAppModal from './components/WhatsApp/WhatsAppModal'
import ErrorBoundary from './components/Common/ErrorBoundary'
import ChatPage from './pages/ChatPage'
import BrowseSchemesPage from './pages/BrowseSchemesPage'
import SavedPage from './pages/SavedPage'
import ProfilePage from './pages/ProfilePage'
import NewsPage from './pages/NewsPage'
import { healthCheck } from './services/api'

const isDesktop = () => typeof window !== 'undefined' && window.innerWidth >= 1024

function App() {
  const [chatKey, setChatKey] = useState(() => Date.now())
  const [language, setLanguage] = useState(() => {
    try { return localStorage.getItem('ns-language') || 'en' } catch { return 'en' }
  })
  const [sidebarOpen, setSidebarOpen] = useState(isDesktop())
  const [appStatus, setAppStatus] = useState(null)
  const [whatsAppOpen, setWhatsAppOpen] = useState(false)
  const location = useLocation()
  const navigate = useNavigate()

  useEffect(() => {
    healthCheck()
      .then(setAppStatus)
      .catch(() => setAppStatus({ status: 'offline' }))
  }, [])

  const handleNewChat = () => {
    navigate('/')
    setChatKey(Date.now())
    if (!isDesktop()) setSidebarOpen(false)
  }

  const handleOpenCheck = (sessionId) => {
    navigate(`/?session_id=${sessionId}`)
    if (!isDesktop()) setSidebarOpen(false)
  }

  const handleLanguageChange = (lang) => {
    setLanguage(lang)
    try { localStorage.setItem('ns-language', lang) } catch { /* not remembered */ }
  }

  const openWhatsApp = () => setWhatsAppOpen(true)

  return (
    <AuthProvider>
      <div className="min-h-screen bg-bg-light">
        <Navbar
          appStatus={appStatus}
          language={language}
          onLanguageChange={handleLanguageChange}
          onMenuClick={() => setSidebarOpen(!sidebarOpen)}
          onWhatsAppClick={openWhatsApp}
        />
        <div className="flex">
          <Sidebar
            isOpen={sidebarOpen}
            onToggle={() => setSidebarOpen(!sidebarOpen)}
            onClose={() => setSidebarOpen(false)}
            onNewChat={handleNewChat}
            onOpenCheck={handleOpenCheck}
            onWhatsAppClick={openWhatsApp}
            appStatus={appStatus}
            language={language}
          />
          <main className={`flex-1 min-w-0 transition-all duration-300 ${sidebarOpen ? 'lg:ml-60' : 'ml-0'}`}>
            <ErrorBoundary resetKey={location.key}>
            <Routes>
              <Route
                path="/"
                element={
                  <ChatPage
                    key={chatKey}
                    language={language}
                    appStatus={appStatus}
                    onNewCheck={handleNewChat}
                  />
                }
              />
              <Route path="/browse" element={<BrowseSchemesPage language={language} />} />
              <Route path="/news" element={<NewsPage language={language} />} />
              <Route path="/saved" element={<SavedPage />} />
              <Route path="/profile" element={<ProfilePage />} />
            </Routes>
            </ErrorBoundary>
          </main>
        </div>
        <WhatsAppModal
          isOpen={whatsAppOpen}
          onClose={() => setWhatsAppOpen(false)}
          enabled={Boolean(appStatus?.whatsapp_enabled)}
          number={appStatus?.whatsapp_number}
          telegramEnabled={Boolean(appStatus?.telegram_enabled)}
          telegramBot={appStatus?.telegram_bot}
        />
      </div>
    </AuthProvider>
  )
}

export default App
