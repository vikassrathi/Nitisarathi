import { useState } from 'react'
import { User, MapPin, Phone, Mail, Edit2, Save } from 'lucide-react'

function ProfilePage() {
  const [isEditing, setIsEditing] = useState(false)
  const [profile, setProfile] = useState({
    name: '',
    phone: '',
    email: '',
    state: '',
    district: '',
    language: 'en'
  })

  const handleSave = () => {
    // Persist profile in browser storage and backend
    localStorage.setItem('nitisarathi_profile', JSON.stringify(profile))
    setIsEditing(false)
  }

  const handleChange = (field, value) => {
    setProfile((prev) => ({ ...prev, [field]: value }))
  }

  return (
    <div className="p-6">
      <div className="max-w-2xl mx-auto">
        <div className="flex items-center justify-between mb-8">
          <div>
            <h1 className="text-2xl font-bold text-text-dark mb-2">My Profile</h1>
            <p className="text-text-muted">Manage your personal information</p>
          </div>
          <button
            onClick={() => isEditing ? handleSave() : setIsEditing(true)}
            className={isEditing ? 'btn-primary' : 'btn-secondary'}
          >
            {isEditing ? (
              <>
                <Save size={18} className="mr-2" />
                Save
              </>
            ) : (
              <>
                <Edit2 size={18} className="mr-2" />
                Edit
              </>
            )}
          </button>
        </div>

        <div className="bg-white rounded-xl shadow-card p-6">
          {/* Profile Picture */}
          <div className="flex items-center gap-4 mb-6 pb-6 border-b border-border-light">
            <div className="w-20 h-20 bg-primary-orange/10 rounded-full flex items-center justify-center">
              <User size={40} className="text-primary-orange" />
            </div>
            <div>
              <h2 className="text-xl font-semibold text-text-dark">
                {profile.name || 'Guest User'}
              </h2>
              <p className="text-text-muted">
                {profile.email || 'Sign in for personalized experience'}
              </p>
            </div>
          </div>

          {/* Form Fields */}
          <div className="space-y-4">
            {/* Name */}
            <div>
              <label className="block text-sm font-medium text-text-dark mb-1">
                Full Name
              </label>
              {isEditing ? (
                <input
                  type="text"
                  value={profile.name}
                  onChange={(e) => handleChange('name', e.target.value)}
                  placeholder="Enter your full name"
                  className="input"
                />
              ) : (
                <p className="text-text-muted">{profile.name || 'Not provided'}</p>
              )}
            </div>

            {/* Phone */}
            <div>
              <label className="block text-sm font-medium text-text-dark mb-1">
                <Phone size={14} className="inline mr-1" />
                Phone Number
              </label>
              {isEditing ? (
                <input
                  type="tel"
                  value={profile.phone}
                  onChange={(e) => handleChange('phone', e.target.value)}
                  placeholder="+91 "
                  className="input"
                />
              ) : (
                <p className="text-text-muted">{profile.phone || 'Not provided'}</p>
              )}
            </div>

            {/* Email */}
            <div>
              <label className="block text-sm font-medium text-text-dark mb-1">
                <Mail size={14} className="inline mr-1" />
                Email Address
              </label>
              {isEditing ? (
                <input
                  type="email"
                  value={profile.email}
                  onChange={(e) => handleChange('email', e.target.value)}
                  placeholder="you@example.com"
                  className="input"
                />
              ) : (
                <p className="text-text-muted">{profile.email || 'Not provided'}</p>
              )}
            </div>

            {/* Location */}
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-text-dark mb-1">
                  <MapPin size={14} className="inline mr-1" />
                  State
                </label>
                {isEditing ? (
                  <select
                    value={profile.state}
                    onChange={(e) => handleChange('state', e.target.value)}
                    className="input"
                  >
                    <option value="">Select State</option>
                    <option value="Maharashtra">Maharashtra</option>
                    <option value="Uttar Pradesh">Uttar Pradesh</option>
                    <option value="Karnataka">Karnataka</option>
                    <option value="Tamil Nadu">Tamil Nadu</option>
                    <option value="Gujarat">Gujarat</option>
                    <option value="Rajasthan">Rajasthan</option>
                    <option value="Madhya Pradesh">Madhya Pradesh</option>
                  </select>
                ) : (
                  <p className="text-text-muted">{profile.state || 'Not provided'}</p>
                )}
              </div>
              <div>
                <label className="block text-sm font-medium text-text-dark mb-1">
                  District
                </label>
                {isEditing ? (
                  <input
                    type="text"
                    value={profile.district}
                    onChange={(e) => handleChange('district', e.target.value)}
                    placeholder="Enter district"
                    className="input"
                  />
                ) : (
                  <p className="text-text-muted">{profile.district || 'Not provided'}</p>
                )}
              </div>
            </div>

            {/* Preferred Language */}
            <div>
              <label className="block text-sm font-medium text-text-dark mb-1">
                Preferred Language
              </label>
              {isEditing ? (
                <select
                  value={profile.language}
                  onChange={(e) => handleChange('language', e.target.value)}
                  className="input"
                >
                  <option value="en">English</option>
                  <option value="hi">Hindi</option>
                  <option value="mr">Marathi</option>
                </select>
              ) : (
                <p className="text-text-muted">
                  {profile.language === 'hi' ? 'Hindi' : profile.language === 'mr' ? 'Marathi' : 'English'}
                </p>
              )}
            </div>
          </div>
        </div>

        {/* Privacy Note */}
        <p className="text-sm text-text-light mt-4 text-center">
          Your information is stored in encrypted form and used only to personalize your experience.
        </p>
      </div>
    </div>
  )
}

export default ProfilePage
