import { createContext, useContext, useState, useEffect, type ReactNode, useMemo } from 'react'

type Theme = 'light' | 'dark' | 'nord' | 'dracula' | 'catppuccin'

interface ThemeContextType {
  theme: Theme
  setTheme: (t: Theme) => Promise<void>
  styles: ThemeStyles
}

interface ThemeStyles {
  bgPage: string
  bgCard: string
  bgInput: string
  bgHover: string
  textPrimary: string
  textSecondary: string
  textMuted: string
  borderColor: string
  borderStrong: string
  headerBg: string
  activeColor: string
}

const ThemeContext = createContext<ThemeContextType>({
  theme: 'light',
  setTheme: async () => {},
  styles: {} as ThemeStyles,
})

const THEME_NAMES: Record<Theme, string> = {
  light: '☀️ 淺色',
  dark: '🌙 深色',
  nord: '❄️ Nord',
  dracula: '🧛 Dracula',
  catppuccin: '🌸 Catppuccin',
}

const THEME_VALUES: Record<Theme, ThemeStyles> = {
  light: {
    bgPage: '#f0f2f5', bgCard: '#ffffff', bgInput: '#ffffff', bgHover: '#e9ecef',
    textPrimary: '#333333', textSecondary: '#666666', textMuted: '#999999',
    borderColor: '#eeeeee', borderStrong: '#dddddd', headerBg: '#ffffff',
    activeColor: '#667eea',
  },
  dark: {
    bgPage: '#1a1b1e', bgCard: '#25262b', bgInput: '#2c2e33', bgHover: '#373a40',
    textPrimary: '#c1c2c5', textSecondary: '#909296', textMuted: '#5c5f66',
    borderColor: '#373a40', borderStrong: '#444444', headerBg: '#25262b',
    activeColor: '#4dabf7',
  },
  nord: {
    bgPage: '#eceff4', bgCard: '#e5e9f0', bgInput: '#d8dee9', bgHover: '#81a1c1',
    textPrimary: '#2e3440', textSecondary: '#3b4252', textMuted: '#4c566a',
    borderColor: '#d8dee9', borderStrong: '#81a1c1', headerBg: '#e5e9f0',
    activeColor: '#5e81ac',
  },
  dracula: {
    bgPage: '#282a36', bgCard: '#343746', bgInput: '#44475a', bgHover: '#6272a4',
    textPrimary: '#f8f8f2', textSecondary: '#bd93f9', textMuted: '#6272a4',
    borderColor: '#44475a', borderStrong: '#bd93f9', headerBg: '#343746',
    activeColor: '#ff79c6',
  },
  catppuccin: {
    bgPage: '#eff1f5', bgCard: '#e6e9ef', bgInput: '#dce0e8', bgHover: '#ccd0da',
    textPrimary: '#4c4f69', textSecondary: '#5c5f77', textMuted: '#6c6f85',
    borderColor: '#ccd0da', borderStrong: '#9ca0b0', headerBg: '#e6e9ef',
    activeColor: '#ea76cb',
  },
  }


function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(() => {
    const saved = localStorage.getItem('theme')
    if (saved && ['light', 'dark', 'nord', 'dracula', 'catppuccin'].includes(saved)) return saved as Theme
    return 'light'
  })

  const styles = useMemo(() => THEME_VALUES[theme], [theme])

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
  }, [theme])

  const setTheme = async (t: Theme) => {
    setThemeState(t)
    localStorage.setItem('theme', t)
    try {
      const token = localStorage.getItem('token')
      if (token) {
        const res = await fetch('/api/v1/config', {
          method: 'PUT',
          headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
          body: JSON.stringify({ frontend: { theme: t } }),
        })
        await res.json()
      }
    } catch {
      /* persist to config is best-effort */
    }
  }

  return (
    <ThemeContext.Provider value={{ theme, setTheme, styles }}>
      {children}
    </ThemeContext.Provider>
  )
}

function useTheme() {
  return useContext(ThemeContext)
}

export { ThemeProvider, useTheme, THEME_NAMES }
export type { Theme }
