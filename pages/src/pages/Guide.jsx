
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

export default function Guide() {
  const { t } = useTranslation()
  const [tab, setTab] = useState('pip')

  const pip = t('guide.pip', { returnObjects: true }) || { steps: [] }
  const docker = t('guide.docker', { returnObjects: true }) || { steps: [] }
  const current = tab === 'docker' ? docker : pip
  const configItems = t('guide.config_items', { returnObjects: true }) || []

  return (
    <div>
      <section className="section">
        <h2 style={{ textAlign: 'center' }}>{t('guide.heading')}</h2>

        <div className="tabs">
          <button
            className={`tab ${tab === 'docker' ? 'tab-active' : ''}`}
            onClick={() => setTab('docker')}
          >
            {t('guide.tabs.docker')}
          </button>
          <button
            className={`tab ${tab === 'pip' ? 'tab-active' : ''}`}
            onClick={() => setTab('pip')}
          >
            {t('guide.tabs.pip')}
          </button>
        </div>
        <p className="guide-mode-title">{current.title}</p>
        <div className="steps">
          {current.steps.map((s, i) => (
            <div key={i} className="step">
              <div className="step-num">{i + 1}</div>
              <div className="step-body">
                <h3>{s.title}</h3>
                <pre><code>{s.code}</code></pre>
              </div>
            </div>
          ))}
        </div>
        <p className="guide-note">{t('guide.note')}</p>

        <h3 style={{ textAlign: 'center', marginTop: 60 }}>{t('guide.config_heading')}</h3>
        <div className="feature-grid" style={{ marginTop: 20 }}>
          {configItems.map((item, i) => (
            <a key={i} href={item.link} className="feature-card nav-card">
              <h3>{item.title}</h3>
              <p>{item.desc}</p>
            </a>
          ))}
        </div>
      </section>
    </div>
  )
}
