import { ContractViolation, MockUnavailable, validateMockRequest } from './client'
import type { BrowserOperation, LiveTransportBoundary, MockRequest, MockResponse } from './client'

const allowed = new Set<BrowserOperation>([
  'createRegistrationRequest', 'login', 'verifyEmail', 'resendVerification', 'forgotPassword',
  'resetPassword', 'refresh', 'logout', 'listSessions', 'revokeSession', 'setupMfa', 'verifyMfa',
  'listOrganizations', 'getOrganization', 'adminUsers', 'adminAssignRole', 'getCreditBalance',
])

/** Same-origin only. No JWT storage, external endpoint, demo fallback or automatic mutation retry. */
export class LiveTransport implements LiveTransportBoundary {
  readonly mode = 'live' as const
  constructor(private origin: string, private fetcher: typeof fetch = fetch.bind(globalThis)) {}
  async send(request: MockRequest): Promise<MockResponse> {
    if (!allowed.has(request.operation)) throw new ContractViolation(request.operation, 'request')
    await validateMockRequest(request)
    const target = new URL(request.path, this.origin)
    if (target.origin !== this.origin || !target.pathname.startsWith('/api/v1/') || target.protocol !== 'https:') {
      throw new ContractViolation(request.operation, 'request')
    }
    const headers = new Headers({ Accept: 'application/json' })
    for (const [name, value] of Object.entries(request.input.headers ?? {})) {
      if (name === 'Origin') {
        if (value !== this.origin) throw new ContractViolation(request.operation, 'request')
        continue // Browser supplies Origin; never override it.
      }
      if (!['X-CSRF-Token', 'Idempotency-Key'].includes(name)) throw new ContractViolation(request.operation, 'request')
      headers.set(name, value)
    }
    const body = request.input.body === undefined ? undefined : JSON.stringify(request.input.body)
    if (body !== undefined) headers.set('Content-Type', 'application/json')
    let response: Response
    try {
      response = await this.fetcher(target, { method: request.method, credentials: 'include',
        cache: 'no-store', redirect: 'error', headers, body })
    } catch { throw new MockUnavailable() }
    const raw = await response.text()
    if (!raw) return { status: response.status }
    if (!response.headers.get('content-type')?.includes('application/json')) throw new ContractViolation(request.operation, 'response')
    try { return { status: response.status, body: JSON.parse(raw) } }
    catch { throw new ContractViolation(request.operation, 'response') }
  }
}

export function readCsrf(cookie: string): string | undefined {
  const matches = cookie.split(';').map(v => v.trim()).filter(v => v.startsWith('axora_csrf='))
  return matches.length === 1 ? matches[0]?.slice('axora_csrf='.length) || undefined : undefined
}
