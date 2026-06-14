import { Routes, Route, NavLink } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import Product from './pages/Product.jsx'
import Guide from './pages/Guide.jsx'
import Features from './pages/Features.jsx'
import Docs from './pages/Docs.jsx'
import './App.css'

const LANG_NAMES = {
  zh: '中文',
  en: 'English',
  ja: '日本語',
  ko: '한국어',
  fr: 'Français',
  de: 'Deutsch',
  es: 'Español',
  ru: 'Русский',
  pl: 'Polski',
  uk: 'Українська',
  cs: 'Čeština',
  ro: 'Română',
  bg: 'Български',
}

function App() {
  const { t, i18n } = useTranslation()

  return (
    <div className="app">
      <nav className="nav">
        <NavLink to="/" className="logo">MindNav</NavLink>
        <div className="nav-links">
          <NavLink to="/features" className={({ isActive }) => isActive ? 'nav-active' : ''}>
            {t('app.nav.product')}
          </NavLink>
          <NavLink to="/guide" className={({ isActive }) => isActive ? 'nav-active' : ''}>
            {t('app.nav.guide')}
          </NavLink>
          <NavLink to="/docs" className={({ isActive }) => isActive ? 'nav-active' : ''}>
            {t('app.nav.docs')}
          </NavLink>
          <a href="https://github.com/openclawchen8-lgtm/mindnav-codeagent" target="_blank">GitHub</a>
          <select
            className="lang-select"
            value={i18n.language}
            onChange={e => i18n.changeLanguage(e.target.value)}
          >
            {Object.entries(LANG_NAMES).map(([code, name]) => (
              <option key={code} value={code}>{name}</option>
            ))}
          </select>
        </div>
      </nav>

      <Routes>
        <Route path="/" element={<Product />} />
        <Route path="/features" element={<Features />} />
        <Route path="/guide" element={<Guide />} />
        <Route path="/docs" element={<Docs />} />
      </Routes>

      <footer className="footer">
        <p>MIT License &copy; {new Date().getFullYear()}</p>
        <p>{t('app.footer')}</p>
        <p><a href="https://github.com/openclawchen8-lgtm/mindnav-codeagent" target="_blank">GitHub</a></p>
      </footer>
    </div>
  )
}

export default App