import { ApiClient, ApiError, SessionRequired } from './client'
import type { Schemas } from './client'
import { LiveTransport, readCsrf } from './live-transport'
import type { SessionState } from './session'

type State = SessionState | { status: 'loading' } | { status: 'unavailable' }
const signedOut: State = { status: 'signed-out' }
const lockName = 'axora-auth-cookie-v1'

class LiveSession {
  #state: State = { status: 'loading' }
  #listeners = new Set<() => void>()
  #refresh?: Promise<void>
  #binding?: string
  #invalidCookieBinding?: string
  #channel?: BroadcastChannel
  readonly api = new ApiClient(new LiveTransport(window.location.origin), () => readCsrf(document.cookie))
  constructor() {
    if (typeof BroadcastChannel !== 'undefined') {
      this.#channel = new BroadcastChannel(lockName)
      this.#channel.onmessage = () => { this.set({ status: 'loading' }); void this.restore() }
    }
  }
  subscribe = (fn: () => void) => { this.#listeners.add(fn); return () => { this.#listeners.delete(fn) } }
  snapshot = () => this.#state
  private set(state: State) { if (state.status !== 'authenticated') this.#binding = undefined; this.#state = state; this.#listeners.forEach(fn => fn()) }
  private accept(result: Schemas['LoginResult']) {
    if (result.mfa_required) this.set({ status: 'mfa-required', challengeId: result.mfa_challenge_id })
    else {
      const { csrf_token: csrf, ...session } = result
      if (csrf !== readCsrf(document.cookie)) throw new SessionRequired()
      this.#binding = csrf
      this.#invalidCookieBinding = undefined
      this.set({ status: 'authenticated', session })
    }
  }
  private async exclusive<T>(fn: () => Promise<T>): Promise<T> {
    if (!navigator.locks) return Promise.reject(new SessionRequired())
    return navigator.locks.request(lockName, fn)
  }
  private changed() { this.#channel?.postMessage('session-changed') }
  restore = (): Promise<void> => {
    if (this.#refresh) return this.#refresh
    this.#refresh = this.exclusive(async () => {
      if (!readCsrf(document.cookie)) { this.set(signedOut); return }
      try { this.accept(await this.api.call('refresh')) }
      catch (error) {
        if (error instanceof ApiError && [401, 403].includes(error.status)) { this.#invalidCookieBinding = readCsrf(document.cookie); this.set(signedOut) }
        else { this.set({ status: 'unavailable' }); throw error }
      }
    }).catch(() => { this.set({ status: 'unavailable' }) }).finally(() => { this.#refresh = undefined })
    return this.#refresh
  }
  async login(body: Schemas['Login']) {
    await this.exclusive(async () => {
      if (readCsrf(document.cookie) && readCsrf(document.cookie) !== this.#invalidCookieBinding) throw new SessionRequired()
      this.accept(await this.api.call('login', { body }))
      if (this.#state.status === 'authenticated') this.changed()
    })
  }
  async verify(challenge_id: string, code: string) {
    await this.exclusive(async () => { this.accept(await this.api.call('verifyMfa', { body: { challenge_id, code } })); this.changed() })
  }
  async authenticated<T>(action: () => Promise<T>): Promise<T> {
    return this.exclusive(async () => {
      if (this.#state.status !== 'authenticated' || !readCsrf(document.cookie)) throw new SessionRequired()
      const original = this.#state.session.user.id
      if (this.#binding !== readCsrf(document.cookie) || Date.parse(this.#state.session.expires_at) - Date.now() < 30_000) {
        this.accept(await this.api.call('refresh'))
        if (this.#state.status !== 'authenticated' || this.#state.session.user.id !== original) throw new SessionRequired()
      }
      try { return await action() }
      catch (error) {
        if (error instanceof ApiError && error.status === 401) { this.#invalidCookieBinding = readCsrf(document.cookie); this.set(signedOut) }
        throw error
      }
    })
  }
  async logout() {
    await this.exclusive(async () => {
      if (readCsrf(document.cookie)) {
        try {
          const original = this.#state.status === 'authenticated' ? this.#state.session.user.id : undefined
          if (this.#state.status !== 'authenticated' || this.#binding !== readCsrf(document.cookie) || Date.parse(this.#state.session.expires_at) - Date.now() < 30_000) this.accept(await this.api.call('refresh'))
          if (original && this.#state.status === 'authenticated' && this.#state.session.user.id !== original) throw new SessionRequired()
          await this.api.call('logout')
        }
        catch (error) { if (!(error instanceof ApiError && error.status === 401)) throw error; this.#invalidCookieBinding = readCsrf(document.cookie) }
      }
      this.set(signedOut); this.changed()
    })
  }
  async revoke(id: string, current: boolean) {
    await this.authenticated(() => this.api.call('revokeSession', { path: { session_id: id } }))
    if (current) { this.set(signedOut); this.changed() }
  }
  async reset(body: Schemas['PasswordReset']) {
    await this.exclusive(async () => { await this.api.call('resetPassword', { body }); this.set(signedOut); this.changed() })
  }
}
export const liveSession = new LiveSession()
