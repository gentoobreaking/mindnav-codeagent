
import { useTranslation } from 'react-i18next'

const ROLES = [
  { name: 'PO', color: '#60a5fa' },
  { name: 'PM', color: '#a78bfa' },
  { name: 'Arch', color: '#f472b6' },
  { name: 'Coder', color: '#34d399' },
  { name: 'Security', color: '#fbbf24' },
  { name: 'QA', color: '#fb923c' },
  { name: 'Doc', color: '#2dd4bf' },
  { name: 'Res', color: '#818cf8' },
  { name: 'DevOps', color: '#f59e0b' },
]

const TECH = [
  { name: 'Core', items: ['Python 3.10+', 'LangGraph', 'LangChain'] },
  { name: 'Storage', items: ['Redis', 'ChromaDB', 'KanbanDB'] },
  { name: 'Inference', items: ['OpenAI', 'NVIDIA NIM', 'Ollama', 'OpenRouter'] },
  { name: 'DevOps', items: ['Docker', 'GitHub Actions', 'FastAPI'] },
]

export default function Product() {
  const { t } = useTranslation()

  const coreFeatures = t('product.features.items', { returnObjects: true }) || []
  const advancedFeatures = t('product.advanced.items', { returnObjects: true }) || []

  return (
    <div>
      <section className="hero">
        <div className="hero-content">
          <h1>{t('product.hero.title')}</h1>
          <p className="hero-sub">{t('product.hero.subtitle')}</p>
          <a href="#/features" className="cta">{t('product.hero.cta')}</a>
        </div>
      </section>

      <section className="features">
        <h2>{t('product.features.heading')}</h2>
        <div className="feature-grid">
          {coreFeatures.map((f, i) => (
            <div key={i} className="feature-card">
              <h3>{f.title}</h3>
              <p>{f.desc}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="features">
        <h2>{t('product.advanced.heading')}</h2>
        <div className="feature-grid">
          {advancedFeatures.map((f, i) => (
            <div key={i} className="feature-card">
              <h3>{f.title}</h3>
              <p>{f.desc}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="section">
        <h2>{t('product.roles.heading')}</h2>
        <p className="section-desc">{t('product.roles.desc')}</p>
        <div className="agent-grid">
          {ROLES.map(a => (
            <div key={a.name} className="agent-card" style={{ borderColor: a.color, color: a.color }}>
              {a.name}
            </div>
          ))}
        </div>
      </section>

      <section className="section arch-section">
        <h2>{t('product.arch.heading')}</h2>
        <p className="section-desc">{t('product.arch.desc')}</p>
        <div className="arch-diagram">
          <div className="arch-layer">
            <div className="layer-label">Supervisor</div>
            <div className="arch-box supervisor-box">
              <span className="box-title">Supervisor</span>
              <span className="box-sub">@mention → description → fallback</span>
            </div>
            <div className="layer-connector">▼ route ▼</div>
          </div>
          <div className="arch-layer">
            <div className="layer-label">Agents</div>
            <div className="agent-grid">
              {['PO','PM','Arch','Coder','Security','QA','Doc','Res','DevOps'].map(a => (
                <div key={a} className="agent-card" style={{ borderColor: '#60a5fa', color: '#60a5fa' }}>
                  {a}
                </div>
              ))}
            </div>
            <div className="layer-connector">▼ call ▼</div>
          </div>
          <div className="arch-layer">
            <div className="layer-label">Tools</div>
            <div className="tool-tags">
              {['file','search','shell','git','web','kanban','lsp','SafeShell','MCP','Registry'].map(tool => (
                <span key={tool} className="tool-tag">{tool}</span>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section className="section">
        <h2>{t('product.tech.heading')}</h2>
        {TECH.map(cat => (
          <div key={cat.name} className="tech-category">
            <h3 className="tech-category-title">{cat.name}</h3>
            <div className="tech-tags">
              {cat.items.map((item, i) => (
                <span key={i} className="tag">{item}</span>
              ))}
            </div>
          </div>
        ))}
      </section>
    </div>
  )
}
