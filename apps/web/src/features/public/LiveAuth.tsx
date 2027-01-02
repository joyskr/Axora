import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import type { FormEvent } from 'react'
import { Link, Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { liveSession as session } from '../../api/live-session'
import { failureNotice } from '../../api/client'
import type { Schemas } from '../../api/client'

export function useLiveSession() { return useSyncExternalStore(session.subscribe, session.snapshot) }
export function LiveGuard() {
  const state = useLiveSession()
  useEffect(() => { if (state.status === 'loading') void session.restore() }, [state.status])
  if (state.status === 'loading') return <h1>Checking session…</h1>
  if (state.status === 'unavailable') return <section className="panel"><h1>Session service unavailable</h1><button onClick={() => void session.restore()}>Retry</button></section>
  if (state.status !== 'authenticated') return <Navigate to="/login" replace />
  return <Outlet />
}

export function LiveAuth() {
  const location = useLocation()
  const navigate = useNavigate()
  const state = useLiveSession()
  const mode = location.pathname
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [consent, setConsent] = useState(false)
  const [token, setToken] = useState('')
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const termsVersion = import.meta.env.VITE_AXORA_TERMS_VERSION as string | undefined
  useEffect(() => { if (state.status === 'loading') void session.restore() }, [state.status])
  const challenge = state.status === 'mfa-required' && mode === '/login' ? state.challengeId : null
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setNotice('')
    try {
      if (challenge) await session.verify(challenge, code)
      else if (mode === '/signup') {
        if (!termsVersion || !consent) throw new Error('Terms unavailable')
        await session.api.call('createRegistrationRequest', { headers: { Origin: window.location.origin }, body: { email, password, ...(name ? { display_name: name } : {}), terms_version: termsVersion } })
        setNotice('If eligible, check your email for verification instructions. Then sign in.')
      } else if (mode === '/forgot-password') {
        await session.api.call('forgotPassword', { body: { email } }); setNotice('If eligible, password recovery instructions will be sent.')
      } else if (mode === '/resend-verification') {
        await session.api.call('resendVerification', { body: { email } }); setNotice('If eligible, verification instructions will be sent.')
      } else if (mode === '/verify-email') {
        await session.api.call('verifyEmail', { body: { token } }); setNotice('Verification completed. You may sign in.')
      } else if (mode === '/reset-password') {
        await session.reset({ token, new_password: password }); navigate('/login', { replace: true })
      } else { await session.login({ email, password }) }
    } catch (error) { setNotice(failureNotice(error).message) }
    finally { setBusy(false); setPassword(''); setToken(''); setCode('') }
  }
  if (state.status === 'loading') return <section className="public-page"><h1>Checking session…</h1></section>
  if (state.status === 'unavailable') return <section className="public-page"><h1>Session service unavailable</h1><button onClick={() => void session.restore()}>Retry</button></section>
  if (state.status === 'authenticated' && ['/login', '/signup'].includes(mode)) return <Navigate to="/app" replace />
  const title = challenge ? 'Verify authenticator' : ({ '/signup': 'Create account', '/forgot-password': 'Recover password', '/reset-password': 'Reset password', '/verify-email': 'Verify email', '/resend-verification': 'Resend verification' }[mode] ?? 'Sign in')
  const hasEmail = !challenge && !['/verify-email', '/reset-password'].includes(mode)
  const hasPassword = !challenge && ['/login', '/signup', '/reset-password'].includes(mode)
  return <section className="public-page auth-page"><div className="auth-form panel">
    <h1>{title}</h1><p>Authentication integration environment. Use test accounts only.</p>
    <form onSubmit={submit}>
      {hasEmail && <label>Email<input type="email" autoComplete="email" required value={email} maxLength={254} onChange={e => setEmail(e.target.value)} /></label>}
      {mode === '/signup' && <label>Display name<input autoComplete="name" value={name} maxLength={100} onChange={e => setName(e.target.value)} /></label>}
      {hasPassword && <label>{mode === '/reset-password' ? 'New password' : 'Password'}<input type="password" required autoComplete={mode === '/login' ? 'current-password' : 'new-password'} minLength={mode === '/login' ? 1 : 12} maxLength={256} value={password} onChange={e => setPassword(e.target.value)} /></label>}
      {['/verify-email', '/reset-password'].includes(mode) && <label>Token from your email<input type="password" autoComplete="off" required value={token} onChange={e => setToken(e.target.value)} /></label>}
      {challenge && <label>Authenticator code<input autoComplete="one-time-code" inputMode="numeric" required value={code} onChange={e => setCode(e.target.value)} /></label>}
      {mode === '/signup' && <label className="auth-check"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} required /> Accept test terms ({termsVersion || 'not configured'})</label>}
      <button className="primary" disabled={busy || (mode === '/signup' && !termsVersion)} type="submit">{busy ? 'Please wait…' : title}</button>
    </form>
    {notice && <p role="status">{notice}</p>}
    <p><Link to="/login">Sign in</Link> · <Link to="/signup">Create account</Link> · <Link to="/forgot-password">Forgot password?</Link></p>
    <p><Link to="/verify-email">Verify email</Link> · <Link to="/resend-verification">Resend verification</Link> · <Link to="/reset-password">Reset password</Link></p>
  </div></section>
}

export function LiveAccount() {
  const state = useLiveSession()
  const [balance, setBalance] = useState<Schemas['Balance']>()
  const [sessions, setSessions] = useState<Schemas['SessionPage']>()
  const [orgs, setOrgs] = useState<Schemas['OrganizationPage']>()
  const [mfa, setMfa] = useState<Schemas['MfaSetup']>()
  const [code, setCode] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  async function run(action: () => Promise<void>) {
    setBusy(true); setNotice('')
    try { await action() } catch (error) { setNotice(failureNotice(error).message) }
    finally { setBusy(false) }
  }
  async function load() {
    setSessions(await session.authenticated(() => session.api.call('listSessions')))
    setOrgs(await session.authenticated(() => session.api.call('listOrganizations')))
  }
  if (state.status !== 'authenticated') return null
  const orgId = state.session.organization.id
  return <section className="panel auth-form"><h1>Account &amp; security</h1>
    <p>{state.session.user.display_name || state.session.user.email}</p><p>{state.session.organization.name} · {state.session.organization.role}</p>
    <p role="status">{notice}</p>
    <h2>Credit balance</h2>
    <button className="secondary" disabled={busy} onClick={() => void run(async () => setBalance(await session.authenticated(() => session.api.call('getCreditBalance', { path: { org_id: orgId } }))))}>Load credit balance</button>
    {balance && <div><p>Paid credits: {balance.paid_available_units / 1000}</p><p>Subscription credits: {balance.subscription_available_units / 1000}</p><p>Purchased credits: {balance.purchased_available_units / 1000}</p><p>Promotional credits: {balance.promotional_available_units / 1000}</p><p>Reserved credits: {balance.reserved_units / 1000}</p><p>Frozen credits: {balance.frozen_units / 1000}</p></div>}
    <button className="secondary" disabled={busy} onClick={() => void run(load)}>Load sessions and workspaces</button>
    {orgs?.items.map(org => <p key={org.id}>{org.name} · {org.role} · {org.kind}</p>)}
    {orgs?.next_cursor && <button disabled={busy} onClick={() => void run(async () => { const next = await session.authenticated(() => session.api.call('listOrganizations', { query: { cursor: orgs.next_cursor! } })); setOrgs({ ...next, items: [...orgs.items, ...next.items] }) })}>More workspaces</button>}
    {sessions?.items.map(item => <div key={item.id}><p>{item.current ? 'Current session' : 'Other session'} · {new Date(item.created_at).toLocaleString()} {item.revoked_at ? '· Revoked' : ''}</p>
      {!item.revoked_at && <button disabled={busy} onClick={() => void run(async () => { if (window.confirm('Revoke this session?')) { await session.revoke(item.id, item.current); if (!item.current) await load() } })}>Revoke session</button>}</div>)}
    {sessions?.next_cursor && <button disabled={busy} onClick={() => void run(async () => { const next = await session.authenticated(() => session.api.call('listSessions', { query: { cursor: sessions.next_cursor! } })); setSessions({ ...next, items: [...sessions.items, ...next.items] }) })}>More sessions</button>}
    <h2>Multi-factor authentication</h2>
    <button disabled={busy} className="secondary" onClick={() => void run(async () => setMfa(await session.authenticated(() => session.api.call('setupMfa'))))}>Set up authenticator</button>
    {mfa && <form onSubmit={e => { e.preventDefault(); void run(async () => { await session.verify(mfa.challenge_id, code); setMfa(undefined); setCode(''); setNotice('Authenticator verified.') }) }}>
      <p>Enter this key in your authenticator app. Do not share it.</p><code>{new URL(mfa.provisioning_uri).searchParams.get('secret')}</code>
      <label>Authenticator code<input required autoComplete="one-time-code" inputMode="numeric" value={code} onChange={e => setCode(e.target.value)} /></label>
      <button disabled={busy}>Confirm authenticator</button><button type="button" onClick={() => { setMfa(undefined); setCode('') }}>Cancel setup</button>
    </form>}
    <p><button className="primary" disabled={busy} onClick={() => void run(() => session.logout())}>Sign out</button></p>
  </section>
}

export function LiveAdmin() {
  const [page, setPage] = useState<Schemas['AdminUserPage']>()
  const [user, setUser] = useState('')
  const [role, setRole] = useState<Schemas['RoleAssignment']['role_code']>('SUPPORT_AGENT')
  const [reason, setReason] = useState('')
  const roleRequest = useRef<{ fingerprint: string; key: string } | undefined>(undefined)
  const [enabled, setEnabled] = useState(true)
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  async function run(action: () => Promise<void>) {
    setBusy(true); setNotice('')
    try { await action() } catch (error) { setNotice(failureNotice(error).message) }
    finally { setBusy(false) }
  }
  return <section className="panel auth-form"><h1>Administration access</h1><p>Permissions are enforced by the backend. No simulated role switching.</p>
    <button disabled={busy} onClick={() => void run(async () => setPage(await session.authenticated(() => session.api.call('adminUsers'))))}>Load users</button>
    {page?.items.map(item => <p key={item.id}>{item.email_redacted} · {item.status} <button onClick={() => setUser(item.id)}>Select</button></p>)}
    {page?.next_cursor && <button disabled={busy} onClick={() => void run(async () => { const next = await session.authenticated(() => session.api.call('adminUsers', { query: { cursor: page.next_cursor! } })); setPage({ ...next, items: [...page.items, ...next.items] }) })}>More users</button>}
    <h2>Role assignment</h2><p>Requires independent role-management permission. Directory permission is not required; use a verified target user ID.</p>
    <form onSubmit={e => { e.preventDefault(); if (!window.confirm('Apply this role change?')) return; void run(async () => {
      const body = { role_code: role, reason, enabled }
      const fingerprint = JSON.stringify([user, body])
      if (roleRequest.current?.fingerprint !== fingerprint) roleRequest.current = { fingerprint, key: crypto.randomUUID() }
      const key = roleRequest.current.key
      await session.authenticated(() => session.api.call('adminAssignRole', { path: { user_id: user }, headers: { 'Idempotency-Key': key }, body }))
      roleRequest.current = undefined; setNotice('Role change accepted.'); setReason('')
    }) }}>
      <label>User ID<input required value={user} onChange={e => setUser(e.target.value)} /></label>
      <label>Role<select value={role} onChange={e => setRole(e.target.value as typeof role)}>{['SUPPORT_AGENT', 'CONTENT_MODERATOR', 'FINANCE_ADMIN', 'TECHNICAL_ADMIN', 'SUPER_ADMIN'].map(item => <option key={item}>{item}</option>)}</select></label>
      <label>Reason<input required maxLength={1000} value={reason} onChange={e => setReason(e.target.value)} /></label>
      <label><input type="checkbox" checked={enabled} onChange={e => setEnabled(e.target.checked)} /> Grant role (uncheck to revoke)</label>
      <button disabled={busy}>Apply role change</button>
    </form>
    <p role="status">{notice}</p>
  </section>
}
