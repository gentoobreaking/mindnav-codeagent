import { ReactNode, useState, useRef, useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useTheme, THEME_NAMES } from './ThemeProvider'
import type { Theme } from './ThemeProvider'

interface LayoutProps {
  children: ReactNode
  title: string
  onRefresh?: () => void
  onLogout?: () => void
}

export function Layout({ children, title, onRefresh, onLogout }: LayoutProps) {
  const location = useLocation()
  const { theme, setTheme, styles } = useTheme()
  const [menuOpen, setMenuOpen] = useState(false)
  const [hoveredTheme, setHoveredTheme] = useState<string | null>(null)
  const menuRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false)
      }
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  const tabs = [
    { id: 'analytics', label: '📊 統計總覽', path: '/analytics' },
    { id: 'projects', label: '📁 專案總覽', path: '/' },
    { id: 'pending', label: '📋 待辦任務', path: '/pending' },
    { id: 'board', label: '📋 Board', path: '/board' },
    { id: 'workers', label: '⚡ Workers', path: '/workers' },
    { id: 'git', label: '📜 Git', path: '/git' },
    { id: 'sessions', label: '💬 Sessions', path: '/sessions' },
    { id: 'logs', label: '📋 Logs', path: '/logs' },
    { id: 'keys', label: '🔑 API Keys', path: '/keys' },
    { id: 'skills', label: '🛠 Skills', path: '/skills' },
    { id: 'roles', label: '🎭 Roles', path: '/roles' },
    { id: 'config', label: '⚙️  Config', path: '/config' },
    { id: 'semantic', label: '🧠 Semantic', path: '/semantic' },
  ]

  const themeOptions: Theme[] = ['light', 'dark', 'nord', 'dracula', 'catppuccin']

  return (
    <div className="min-h-screen transition-all duration-500" style={{ backgroundColor: styles.bgPage }}>
      <header className="flex items-center justify-between px-8 py-6 max-w-[1400px] mx-auto flex-wrap gap-3">
        <div className="flex items-center gap-2">
          <h1 className="text-2xl font-semibold" style={{ color: styles.textPrimary }}>
            {title} <span className="text-[14px] opacity-50">({theme.toUpperCase()})</span>
          </h1>
          <span className="text-[11px] bg-red-500 text-white px-2 py-0.5 rounded-full font-bold animate-pulse">V2.6 PRO</span>
        </div>
        <div className="flex gap-2.5 items-center">
          <div className="relative" ref={menuRef}>
            <button
              onClick={() => setMenuOpen(v => !v)}
              className="px-3 py-2 text-[13px] rounded-md transition-all border shadow-sm"
              style={{
                borderColor: styles.borderStrong,
                backgroundColor: styles.bgCard,
                color: styles.textSecondary
              }}
            >
              {THEME_NAMES[theme]}
            </button>
            {menuOpen && (
              <div
                className="absolute right-0 top-full mt-1 rounded-md shadow-2xl z-50 min-w-[180px] p-1.5"
                style={{
                  backgroundColor: styles.bgCard,
                  border: `1px solid ${styles.borderColor}`,
                }}
              >
                <div className="px-3 py-1 text-[10px] uppercase font-bold opacity-30 mb-1">Select Theme</div>
                {themeOptions.map(t => {
                  const active = theme === t
                  const activeBg = `color-mix(in srgb, ${styles.activeColor}, transparent 92%)`
                  const isHovered = hoveredTheme === t
                  return (
                    <button
                      key={t}
                      onClick={() => { setTheme(t); setMenuOpen(false) }}
                      onMouseEnter={() => setHoveredTheme(t)}
                      onMouseLeave={() => setHoveredTheme(null)}
                      className="block w-full text-left px-3 py-2.5 text-[13px] rounded-md mb-0.5"
                      style={{
                        color: active ? styles.activeColor : (isHovered ? styles.textPrimary : styles.textSecondary),
                        backgroundColor: active ? activeBg : (isHovered ? styles.bgHover : 'transparent'),
                        fontWeight: active ? 700 : 400,
                      }}
                    >
                      <div className="flex items-center justify-between">
                        <span>{THEME_NAMES[t]}</span>
                        {active && <span style={{ color: styles.activeColor }}>✓</span>}
                      </div>
                    </button>
                  )
                })}
              </div>
            )}
          </div>
          {onRefresh && (
            <button
              onClick={onRefresh}
              className="px-4 py-2 text-[13px] rounded-md transition-all border"
              style={{
                borderColor: styles.borderStrong,
                backgroundColor: styles.bgCard,
                color: styles.textSecondary
              }}
              onMouseEnter={e => e.currentTarget.style.backgroundColor = styles.bgHover}
              onMouseLeave={e => e.currentTarget.style.backgroundColor = styles.bgCard}
            >
              🔄 重新整理
            </button>
          )}
          {onLogout && (
            <button
              onClick={onLogout}
              className="px-4 py-2 text-[13px] rounded-md transition-all border"
              style={{
                borderColor: styles.borderStrong,
                backgroundColor: styles.bgCard,
                color: styles.textSecondary
              }}
              onMouseEnter={e => e.currentTarget.style.backgroundColor = styles.bgHover}
              onMouseLeave={e => e.currentTarget.style.backgroundColor = styles.bgCard}
            >
              登出
            </button>
          )}
        </div>
      </header>

      <div className="px-8 max-w-[1400px] mx-auto">
        <nav className="flex border-b-2 mb-5" style={{ borderColor: styles.borderColor }}>
          {tabs.map(tab => {
            const isActive = location.pathname === tab.path || (tab.path === '/' && location.pathname.startsWith('/project/'))
            return (
              <Link
                key={tab.id}
                to={tab.path}
                className={`px-6 py-2.5 text-sm border-b-2 -mb-px transition-all ${
                  isActive
                    ? 'font-semibold'
                    : 'border-transparent'
                }`}
                style={{ 
                  color: isActive ? 'var(--color-primary)' : styles.textMuted,
                  borderColor: isActive ? 'var(--color-primary)' : 'transparent'
                }}
              >
                {tab.label}
              </Link>
            )
          })}
        </nav>

        {children}
      </div>
    </div>
  )
}
