
import { useTranslation } from 'react-i18next'

export default function Docs() {
  const { t } = useTranslation()

  const sections = t('docs.sections', { returnObjects: true }) || []

  return (
    <div>
      <section className="section">
        <h2>{t('docs.heading')}</h2>
        <p className="section-desc">{t('docs.desc')}</p>

        {sections.map((section, idx) => (
          <div key={idx} className="docs-section">
            <h3>{section.title}</h3>
            <p className="docs-section-desc">{section.desc}</p>
            
            {section.table && (
              <table className="docs-table">
                <thead>
                  <tr>
                    {section.table.headers.map(h => <th key={h}>{h}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {section.table.rows.map((row, i) => (
                    <tr key={i}>
                      {row.map((cell, j) => <td key={j}>{cell}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            {section.code && (
              <pre className="code-block">
                <code>{section.code}</code>
              </pre>
            )}

            {section.items && (
              <div className="docs-items">
                {section.items.map((item, i) => (
                  <div key={i} className="docs-item">
                    <strong>{item.title}</strong>
                    <span className="docs-item-desc">{item.desc}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </section>
    </div>
  )
}
