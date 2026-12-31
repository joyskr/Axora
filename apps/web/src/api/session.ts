import { ApiError, SessionRequired } from './client'
import type { ApiClient, Schemas } from './client'

export type SessionState = { status: 'signed-out' }
  | { status: 'mfa-required'; challengeId: string }
  | { status: 'authenticated'; session: Omit<Schemas['AuthenticatedSession'], 'csrf_token'> }

/** Memory-only session metadata. Mock credentials are not JWTs; real cookie/Origin enforcement is backend work. */
export class SessionController {
  #state: SessionState = { status: 'signed-out' }
  #csrf: string | undefined
  #busy = false
  #refresh: Promise<SessionState> | undefined
  constructor(private api: ApiClient) {}
  snapshot(): SessionState { return structuredClone(this.#state) }
  csrfToken(): string | undefined { return this.#csrf }
  #accept(result: Schemas['LoginResult']): SessionState {
    this.#csrf = undefined
    if (result.mfa_required) this.#state = { status: 'mfa-required', challengeId: result.mfa_challenge_id }
    else {
      const { csrf_token, ...session } = result
      this.#csrf = csrf_token
      this.#state = { status: 'authenticated', session }
    }
    return this.snapshot()
  }
  #clear() { this.#csrf = undefined; this.#state = { status: 'signed-out' } }
  async #exclusive<T>(action: () => Promise<T>): Promise<T> {
    if (this.#busy) throw new Error('Session action already in progress')
    this.#busy = true
    try { return await action() } finally { this.#busy = false }
  }
  async login(input: Schemas['Login']): Promise<SessionState> {
    return this.#exclusive(async () => {
      if (this.#state.status !== 'signed-out') throw new Error('Sign out before starting another demo session')
      return this.#accept(await this.api.call('login', { body: input }))
    })
  }
  async verifyMfa(code: string): Promise<SessionState> {
    return this.#exclusive(async () => {
      if (this.#state.status !== 'mfa-required') throw new SessionRequired()
      return this.#accept(await this.api.call('verifyMfa', { body: { challenge_id: this.#state.challengeId, code } }))
    })
  }
  refresh(): Promise<SessionState> {
    if (this.#refresh) return this.#refresh
    if (this.#state.status !== 'authenticated') return Promise.reject(new SessionRequired())
    this.#refresh = this.#exclusive(async () => {
      try { return this.#accept(await this.api.call('refresh')) }
      catch (error) {
        if (error instanceof ApiError && [401, 403].includes(error.status)) this.#clear()
        throw error
      }
    }).finally(() => { this.#refresh = undefined })
    return this.#refresh
  }
  async logout(): Promise<SessionState> {
    return this.#exclusive(async () => {
      if (this.#state.status === 'authenticated') {
        try { await this.api.call('logout') }
        catch (error) {
          if (!(error instanceof ApiError && error.status === 401)) throw error
          // Access may expire while the refresh cookie is valid. Rotate, then revoke;
          // a fully expired session needs no further server-side mock action.
          try {
            this.#accept(await this.api.call('refresh'))
            await this.api.call('logout')
          } catch (refreshError) {
            if (!(refreshError instanceof ApiError && refreshError.status === 401)) throw refreshError
          }
        }
      }
      this.#clear()
      return this.snapshot()
    })
  }
}
