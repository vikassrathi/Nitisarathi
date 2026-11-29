import { useEffect, useState } from 'react'
import { Newspaper, ExternalLink, RefreshCw, BadgeCheck } from 'lucide-react'
import { getNews } from '../services/api'

const T = {
  en: {
    title: 'Scheme news', subtitle: 'New government schemes and updates to existing ones, from the last week.',
    official: 'Official (PIB)', all: 'All', officialOnly: 'Official only', ours: 'Schemes we check', refresh: 'Refresh',
    loading: 'Loading news…', none: 'No news right now.',
    offline: 'News could not be loaded (no internet connection). Official sources:',
    note: 'Headlines from the Press Information Bureau and news websites. Open the link to read the full story; check details at your CSC before acting on them.'
  },
  hi: {
    title: 'योजना समाचार', subtitle: 'नई सरकारी योजनाएँ और पुरानी योजनाओं में बदलाव, पिछले एक हफ़्ते के।',
    official: 'सरकारी (PIB)', all: 'सभी', officialOnly: 'सिर्फ़ सरकारी', ours: 'हमारी जाँच वाली योजनाएँ', refresh: 'ताज़ा करें',
    loading: 'समाचार आ रहे हैं…', none: 'अभी कोई समाचार नहीं।',
    offline: 'समाचार नहीं आ सके (इंटरनेट नहीं है)। सरकारी स्रोत:',
    note: 'पत्र सूचना कार्यालय (PIB) और समाचार वेबसाइटों की सुर्ख़ियाँ। पूरी ख़बर के लिए लिंक खोलें; कोई कदम उठाने से पहले CSC पर जानकारी पक्की कर लें।'
  }
}

const OFFICIAL_LINKS = [
  ['Press Information Bureau', 'https://pib.gov.in'],
  ['myScheme', 'https://www.myscheme.gov.in'],
  ['India.gov.in', 'https://www.india.gov.in']
]

function when(seconds, language) {
  if (!seconds) return ''
  const hours = Math.round((Date.now() / 1000 - seconds) / 3600)
  if (hours < 1) return language === 'hi' ? 'अभी' : 'just now'
  if (hours < 24) return language === 'hi' ? `${hours} घंटे पहले` : `${hours} h ago`
  const days = Math.round(hours / 24)
  return language === 'hi' ? `${days} दिन पहले` : `${days} d ago`
}

function NewsPage({ language = 'en' }) {
  const t = T[language] || T.en
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState('all')

  const load = () => {
    setLoading(true)
    getNews(language)
      .then(setData)
      .catch(() => setData({ available: false, items: [] }))
      .finally(() => setLoading(false))
  }
  useEffect(load, [language])

  const items = (data?.items || []).filter((n) =>
    filter === 'official' ? n.official : filter === 'ours' ? n.schemes?.length : true)

  return (
    <div className="p-4 sm:p-6">
      <div className="max-w-3xl mx-auto">
        <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
          <div>
            <h1 className="text-2xl font-bold text-text-dark flex items-center gap-2"><Newspaper size={24} className="text-primary-orange" /> {t.title}</h1>
            <p className="text-text-muted text-sm">{t.subtitle}</p>
          </div>
          <button onClick={load} disabled={loading} className="btn-ghost inline-flex items-center gap-1 text-sm">
            <RefreshCw size={15} className={loading ? 'animate-spin' : ''} /> {t.refresh}
          </button>
        </div>

        <div className="flex gap-2 mb-4">
          {[['all', t.all], ['official', t.officialOnly], ['ours', t.ours]].map(([id, label]) => (
            <button key={id} onClick={() => setFilter(id)}
              className={`rounded-full px-3 py-1 text-sm border ${filter === id ? 'bg-primary-orange text-white border-primary-orange' : 'bg-white border-border-light text-text-dark hover:border-primary-orange'}`}>
              {label}
            </button>
          ))}
        </div>

        {loading && <p className="py-10 text-center text-text-muted">{t.loading}</p>}

        {!loading && data && !data.available && (
          <div className="bg-white rounded-xl shadow-card p-5 text-sm">
            <p className="text-text-muted mb-2">{t.offline}</p>
            <ul className="space-y-1">
              {OFFICIAL_LINKS.map(([label, url]) => (
                <li key={url}><a href={url} target="_blank" rel="noopener noreferrer" className="text-primary-orange underline">{label}</a></li>
              ))}
            </ul>
          </div>
        )}

        {!loading && data?.available && (
          items.length === 0 ? (
            <p className="py-10 text-center text-text-muted">{t.none}</p>
          ) : (
            <ul className="space-y-2">
              {items.map((n) => (
                <li key={n.link}>
                  <a href={n.link} target="_blank" rel="noopener noreferrer"
                    className="block bg-white rounded-xl shadow-card p-4 hover:shadow-md transition-shadow">
                    <p className="font-medium text-text-dark leading-snug">{n.title}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-text-muted">
                      {n.official
                        ? <span className="inline-flex items-center gap-1 text-success font-medium"><BadgeCheck size={13} /> {t.official}</span>
                        : n.source && <span>{n.source}</span>}
                      {n.published ? <span>· {when(n.published, language)}</span> : null}
                      {(n.schemes || []).map((s) => (
                        <span key={s.scheme_id} className="rounded-full bg-primary-orange/10 text-primary-orange px-2 py-0.5">
                          {language === 'hi' ? s.name_hi || s.name : s.name}
                        </span>
                      ))}
                      <ExternalLink size={12} className="ml-auto" />
                    </div>
                  </a>
                </li>
              ))}
            </ul>
          )
        )}

        <p className="mt-6 text-xs text-text-light">{t.note}</p>
      </div>
    </div>
  )
}

export default NewsPage
