
import { useTranslation } from 'react-i18next'

export default function Features() {
  const { t } = useTranslation()

  // Use returnObjects: true to get the array of groups
  const groups = t('features.groups', { returnObjects: true }) || []

  return (
    <div>
      <section className="section">
        <h2>{t('features.heading')}</h2>
        <p className="section-desc">{t('features.desc')}</p>

        {groups.map(group => (
          <div key={group.title} className="feature-group">
            <h3 className="feature-group-title">{group.title}</h3>
            <div className="feature-grid">
              {group.items.map((item, i) => (
                <div key={i} className="feature-card">
                  <h3>{item.title}</h3>
                  <p>{item.desc}</p>
                </div>
              ))}
            </div>
          </div>
        ))}
      </section>
    </div>
  )
}
