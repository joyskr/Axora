import { describe, expect, it } from 'vitest'
import { readTheme, resolveTheme } from './theme'
import { adminNavigation, publicNavigation, workspaceNavigation } from './navigation'

describe('theme policy', () => {
  it('uses dark by default and ignores invalid stored preferences', () => {
    expect(readTheme(null)).toBe('dark')
    expect(readTheme('unknown')).toBe('dark')
  })
  it('supports explicit modes and follows system preference only in system mode', () => {
    expect(resolveTheme('dark', false)).toBe('dark')
    expect(resolveTheme('light', true)).toBe('light')
    expect(resolveTheme('system', true)).toBe('dark')
    expect(resolveTheme('system', false)).toBe('light')
  })
})
describe('navigation foundation', () => {
  it('keeps public, workspace and administrative route paths unique', () => {
    const routes = [...publicNavigation, ...workspaceNavigation, ...adminNavigation].map(item => item.to)
    expect(new Set(routes).size).toBe(routes.length)
  })
  it('keeps admin routes separate from workspace', () => {
    expect(adminNavigation.every(item => item.to.startsWith('/admin'))).toBe(true)
    expect(workspaceNavigation.every(item => !item.to.startsWith('/admin'))).toBe(true)
    expect(adminNavigation).toHaveLength(15)
  })
})
