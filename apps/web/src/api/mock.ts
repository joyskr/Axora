import { ApiClient, MockNotImplemented, operationMetadata, validateMockRequest } from './client'
import type { BrowserOperation, MockRequest, MockResponse, MockTransport, Schemas } from './client'
import { fixtureId, fixtureModels, fixtureOrg, fixturePreferences, fixtureUser } from './fixtures'
import { GenerationMock } from './generation-mock'
import { SessionController } from './session'

const mockOperations = [
  'login', 'verifyMfa', 'refresh', 'logout', 'getAccount', 'getPreferences', 'setPreferences',
  'listOrganizations', 'getOrganization', 'listModels', 'getModel', 'getCreditBalance', 'getStorageUsage',
  'listGenerations', 'listProjects', 'listLibrary', 'listMedia', 'listFavorites', 'listPresets',
  'quoteGeneration', 'submitGeneration', 'getGeneration', 'cancelGeneration', 'getMedia',
] as const satisfies readonly BrowserOperation[]
export const implementedMockOperations: readonly BrowserOperation[] = Object.freeze(mockOperations)

/** Synthetic credentials accepted only by this in-memory mock. Never use real credentials here. */
export const demoLogin: Schemas['Login'] = { email: fixtureUser.email, password: 'synthetic-demo-only' }
export const demoMfaCode = '000000'

type MockOptions = { requireMfa?: boolean; now?: () => number; unavailable?: boolean; failJobs?: boolean }
export class FixtureTransport implements MockTransport {
  readonly mode = 'mock' as const
  #session: Schemas['AuthenticatedSession'] | null = null
  #challenge: string | null = null
  #preferences = structuredClone(fixturePreferences)
  #requestCount = 100
  #now: () => number
  #requireMfa: boolean
  #unavailable: boolean
  #generation: GenerationMock
  constructor(options: MockOptions = {}) {
    this.#now = options.now ?? Date.now
    this.#requireMfa = options.requireMfa ?? false
    this.#unavailable = options.unavailable ?? false
    this.#generation = new GenerationMock(this.#now, () => fixtureId(this.#requestCount++), options.failJobs)
  }
  #success(operation: BrowserOperation, body?: unknown): MockResponse {
    return { status: operationMetadata(operation).success, ...(body === undefined ? {} : { body: structuredClone(body) }) }
  }
  #error(status: number, code: Schemas['ErrorCode'], message: string): MockResponse {
    const problem: Schemas['Error'] = { code, message, details: {}, request_id: fixtureId(this.#requestCount++) }
    return { status, body: problem }
  }
  #newSession(refreshExpiry?: string): Schemas['AuthenticatedSession'] {
    const now = this.#now()
    // Synthetic expiry windows, not production configuration.
    return this.#session = {
      mfa_required: false, user: structuredClone(fixtureUser), organization: structuredClone(fixtureOrg),
      expires_at: new Date(Math.min(now + 15 * 60_000, refreshExpiry ? Date.parse(refreshExpiry) : Infinity)).toISOString(),
      refresh_expires_at: refreshExpiry ?? new Date(now + 24 * 60 * 60_000).toISOString(),
      csrf_token: 'mock-csrf-binding-' + crypto.randomUUID()
    }
  }
  #page<T>(items: T[], input: MockRequest['input']): { items: T[]; next_cursor: string | null } | MockResponse {
    const limit = Number(input.query?.limit ?? 25)
    const cursor = input.query?.cursor
    const offset = cursor === undefined ? 0 : typeof cursor === 'string' && /^fixture:[0-9]+$/.test(cursor) ? Number(cursor.slice(8)) : -1
    if (!Number.isSafeInteger(offset) || offset < 0 || offset > items.length) return this.#error(400, 'INVALID_REQUEST', 'Unknown demo cursor')
    return { items: items.slice(offset, offset + limit), next_cursor: offset + limit < items.length ? 'fixture:' + (offset + limit) : null }
  }

  async send(request: MockRequest): Promise<MockResponse> {
    validateMockRequest(request)
    const { operation, input } = request
    if (!implementedMockOperations.includes(operation)) throw new MockNotImplemented(operation)
    if (this.#unavailable) return this.#error(503, 'TEMPORARILY_UNAVAILABLE', 'Synthetic service unavailable')
    const meta = operationMetadata(operation)
    if (meta.auth !== 'none') {
      const expiration = meta.auth === 'refreshCookie' ? this.#session?.refresh_expires_at : this.#session?.expires_at
      if (!this.#session || expiration === undefined || Date.parse(expiration) <= this.#now()) return this.#error(401, 'AUTH_REQUIRED', 'Demo session expired or absent')
      if (meta.csrf && input.headers?.['X-CSRF-Token'] !== this.#session.csrf_token) return this.#error(403, 'FORBIDDEN', 'Demo CSRF binding rejected')
      if (input.path?.org_id && input.path.org_id !== this.#session.organization.id) return this.#error(403, 'FORBIDDEN', 'Demo organization scope rejected')
    }
    const success = (body?: unknown) => this.#success(operation, body)
    const page = <T>(items: T[]) => {
      const result = this.#page(items, input)
      return 'status' in result ? result : success(result)
    }

    switch (operation) {
      case 'login': {
        const body = input.body as Schemas['Login']
        if (body.email !== demoLogin.email || body.password !== demoLogin.password) return this.#error(401, 'AUTH_REQUIRED', 'Only synthetic demo credentials are accepted')
        // A new demo login replaces the prior demo session; MFA issues no authenticated state.
        this.#session = null
        this.#challenge = null
        if (this.#requireMfa) {
          this.#challenge = fixtureId(this.#requestCount++)
          const result: Schemas['MfaChallenge'] = { mfa_required: true, mfa_challenge_id: this.#challenge }
          return success(result)
        }
        return success(this.#newSession())
      }
      case 'verifyMfa': {
        const body = input.body as Schemas['MfaVerify']
        if (!this.#challenge || body.challenge_id !== this.#challenge || body.code !== demoMfaCode) return this.#error(401, 'AUTH_REQUIRED', 'Demo MFA challenge rejected')
        this.#challenge = null
        return success(this.#newSession())
      }
      case 'refresh': return success(this.#newSession(this.#session!.refresh_expires_at))
      case 'logout': this.#session = null; this.#challenge = null; return success()
      case 'getAccount': return success(fixtureUser)
      case 'getPreferences': return success(this.#preferences)
      case 'setPreferences': this.#preferences = structuredClone(input.body as Schemas['Preferences']); return success(this.#preferences)
      case 'listOrganizations': return page([fixtureOrg])
      case 'getOrganization': return success(fixtureOrg)
      case 'listModels': return page(fixtureModels)
      case 'getModel': {
        const model = fixtureModels.find(item => item.version_id === input.path?.model_version_id)
        return model ? success(model) : this.#error(404, 'NOT_FOUND', 'Demo model not found')
      }
      case 'getCreditBalance': return success(this.#generation.balance())
      case 'getStorageUsage': return success(this.#generation.storage())
      case 'quoteGeneration': case 'submitGeneration': case 'getGeneration': case 'cancelGeneration':
        return this.#generation.handle(request, success, (status, code, message) => this.#error(status, code, message))
      case 'listGenerations': return page(this.#generation.jobs())
      case 'listMedia': return page(this.#generation.media())
      case 'getMedia': {
        const media = this.#generation.getMedia(input.path?.asset_id ?? '')
        return media ? success(media) : this.#error(404,'NOT_FOUND','Demo asset not found')
      }
      case 'listProjects': case 'listLibrary': case 'listFavorites': case 'listPresets':
        return page([])
      default: throw new MockNotImplemented(operation)
    }
  }
}

export function createMockApi(options: MockOptions = {}) {
  const transport = new FixtureTransport(options)
  const api: ApiClient = new ApiClient(transport, () => session.csrfToken())
  const session: SessionController = new SessionController(api)
  return { api, session }
}
