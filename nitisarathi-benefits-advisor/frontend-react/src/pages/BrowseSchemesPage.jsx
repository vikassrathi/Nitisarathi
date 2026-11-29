import { useState, useEffect } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import SchemeList from '../components/Schemes/SchemeList'
import SchemeDetails from '../components/Schemes/SchemeDetails'

function BrowseSchemesPage({ language = 'en' }) {
  const hi = language === 'hi'
  const [selectedSchemeId, setSelectedSchemeId] = useState(null)
  const navigate = useNavigate()
  const location = useLocation()

  // Clicking "Browse Schemes" again (new navigation) returns to the list
  useEffect(() => {
    setSelectedSchemeId(null)
  }, [location.key])

  const handleSchemeSelect = (schemeId) => {
    setSelectedSchemeId(schemeId)
  }

  const handleBack = () => {
    setSelectedSchemeId(null)
  }

  const handleCheckEligibility = (schemeId, schemeName) => {
    // Voice check for this scheme; the family details from the last check are reused
    navigate('/', { state: { checkScheme: schemeId, schemeName } })
  }

  return (
    <div className="p-4 sm:p-6">
      <div className="max-w-6xl mx-auto">
        {!selectedSchemeId && (
          <>
            <h1 className="text-2xl font-bold text-text-dark mb-2">
              {hi ? 'सरकारी योजनाएँ देखें' : 'Browse government schemes'}
            </h1>
            <p className="text-text-muted mb-6">
              {hi ? 'सभी योजनाएँ, उनका लाभ और कौन पात्र है' : 'Every scheme, its benefit, and who can get it'}
            </p>
          </>
        )}

        {selectedSchemeId ? (
          <SchemeDetails
            schemeId={selectedSchemeId}
            onBack={handleBack}
            onCheckEligibility={handleCheckEligibility}
            language={language}
          />
        ) : (
          <SchemeList onSchemeSelect={handleSchemeSelect} language={language} />
        )}
      </div>
    </div>
  )
}

export default BrowseSchemesPage
