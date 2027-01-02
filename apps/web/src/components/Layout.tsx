import { useEffect, useRef } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { ThemeControl } from './ThemeProvider'
import { adminNavigation, publicNavigation, workspaceNavigation } from '../lib/navigation'

export function Brand() {
  return <Link className="brand" to="/" aria-label="Axora home"><span className="brand-mark" aria-hidden="true">⌃</span>axora<span className="accent">.</span></Link>
}

function SkipLink() {
  return <a className="skip" href="#main" onClick={(event) => {
    event.preventDefault()
    document.getElementById('main')?.focus()
  }}>Skip to content</a>
}

function DevelopmentNotice() {
  return <div className="development-notice">{import.meta.env.VITE_AXORA_AUTH_MODE === 'live' ? 'Authentication integration — test accounts only; business modules not connected.' : 'Development preview — no live accounts, payments, generation or GPU provisioning.'}</div>
}
function RouteFocus() {
  const { pathname } = useLocation()
  const previousPath = useRef(pathname)
  useEffect(() => {
    if (previousPath.current !== pathname) {
      document.getElementById('main')?.focus({ preventScroll: true })
      window.scrollTo(0, 0)
    }
    previousPath.current = pathname
  }, [pathname])
  return null
}

export function PublicLayout() {
  return <>
    <SkipLink />
    <header className="public-header">
      <div className="public-bar"><Brand /><nav aria-label="Public navigation" className="public-nav">
        {publicNavigation.map(({ to, label }) => <NavLink to={to} key={to} end>{label}</NavLink>)}
      </nav><ThemeControl /><div className="public-account-actions"><Link className="secondary compact" to="/login">Sign in</Link><Link className="primary compact" to="/signup">Create account</Link></div></div>
    </header>
    <DevelopmentNotice />
    <RouteFocus />
    <main id="main" tabIndex={-1}><Outlet /></main>
    <footer className="public-footer"><Brand /><div><Link to="/legal">Policy preview</Link><Link to="/help">Help</Link><Link to="/login">Sign in</Link></div></footer>
  </>
}

export function WorkspaceLayout({ admin = false }: { admin?: boolean }) {
  const items = admin ? adminNavigation : workspaceNavigation
  const { pathname } = useLocation()
  const dialog = useRef<HTMLDialogElement>(null)
  const openButton = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    dialog.current?.close()
  }, [pathname])
  useEffect(() => {
    const desktop = window.matchMedia('(min-width: 1001px)')
    const closeOnDesktop = () => { if (desktop.matches) dialog.current?.close() }
    desktop.addEventListener('change', closeOnDesktop)
    return () => desktop.removeEventListener('change', closeOnDesktop)
  }, [])
  const navigation = (isDrawer: boolean) => <nav aria-label={admin ? 'Admin operations' : 'Creative workspace'} className="side-links">
    {items.map(({ to, label, icon }) =>
      <NavLink key={to} to={to} end onClick={() => { if (isDrawer) dialog.current?.close() }}><span aria-hidden="true">{icon}</span>{label}</NavLink>)}
    <Link className="switch-link" to={admin ? '/app' : '/admin'}>{admin ? 'Return to workspace' : import.meta.env.VITE_AXORA_AUTH_MODE === 'live' ? 'Administration' : 'Admin design preview'}</Link>
  </nav>
  return <>
    <SkipLink />
    <div className="layout">
      <aside className="desktop-sidebar"><Brand /><div className="side-title">{admin ? 'Administration' : 'Creative workspace'}</div>{navigation(false)}</aside>
      <div className="workspace-main">
        <header className="workspace-header">
          <button className="mobile-menu" type="button" ref={openButton} aria-label="Open navigation" aria-haspopup="dialog" onClick={() => dialog.current?.showModal()}>☰</button>
          <span>{admin ? (import.meta.env.VITE_AXORA_AUTH_MODE === 'live' ? 'Administration' : 'Admin preview') : 'Personal workspace'}</span><ThemeControl />
        </header>
        <DevelopmentNotice />
        <RouteFocus />
        <main className="workspace-content" id="main" tabIndex={-1}><Outlet /></main>
      </div>
    </div>
    <dialog ref={dialog} className="drawer" aria-label={admin ? 'Admin navigation' : 'Workspace navigation'} onClose={() => {
      if (openButton.current && document.activeElement === document.body && openButton.current.getClientRects().length) openButton.current.focus()
    }}>
      <div className="drawer-top"><Brand /><button type="button" aria-label="Close navigation" onClick={() => dialog.current?.close()}>×</button></div>
      {navigation(true)}
    </dialog>
  </>
}
