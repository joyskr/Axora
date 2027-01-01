export const themes = ['dark', 'light', 'system'] as const
export type Theme = (typeof themes)[number]
export const THEME_KEY = 'axora:web:theme'
export function readTheme(value: string | null): Theme {
  return themes.find((option) => option === value) ?? 'dark'
}
export function resolveTheme(theme: Theme, systemDark: boolean): 'dark' | 'light' {
  return theme === 'system' ? (systemDark ? 'dark' : 'light') : theme
}
