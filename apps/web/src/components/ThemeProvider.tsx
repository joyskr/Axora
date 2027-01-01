import { createContext, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { readTheme, resolveTheme, THEME_KEY, themes } from '../lib/theme'
import type { Theme } from '../lib/theme'

const ThemeContext = createContext<{ theme: Theme; setTheme: (theme: Theme) => void } | null>(null)

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(() => {
    try { return readTheme(window.localStorage.getItem(THEME_KEY)) }
    catch { return 'dark' }
  })
  useEffect(() => {
    const system = window.matchMedia('(prefers-color-scheme: dark)')
    function update() {
      document.documentElement.dataset.theme = resolveTheme(theme, system.matches)
    }
    update()
    system.addEventListener('change', update)
    try { window.localStorage.setItem(THEME_KEY, theme) } catch { /* private browser */ }
    return () => system.removeEventListener('change', update)
  }, [theme])
  return <ThemeContext.Provider value={{ theme, setTheme }}>{children}</ThemeContext.Provider>
}

export function useThemePreference() {
  const context = useContext(ThemeContext)
  if (!context) throw new Error('ThemeProvider required')
  return context
}

export function ThemeControl() {
  const context = useThemePreference()
  return <div className="theme-control" role="group" aria-label="Color theme">
    {themes.map((theme) => (
      <button type="button" key={theme} aria-pressed={context.theme === theme} onClick={() => context.setTheme(theme)}>
        {theme[0]?.toUpperCase()}{theme.slice(1)}
      </button>
    ))}
  </div>
}
