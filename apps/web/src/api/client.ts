import { operations } from './generated/contract'
import type { BrowserOperation, OperationRequests, OperationResponses, Schemas } from './generated/contract'
import { loadValidator } from './generated/validators.mjs'

export type { BrowserOperation, OperationRequests, OperationResponses, Schemas }
export type Input<K extends BrowserOperation> = OperationRequests[K]
export type Output<K extends BrowserOperation> = OperationResponses[K]

type Metadata = {
  method: string; path: string; auth: 'none' | 'cookieAuth' | 'refreshCookie'
  csrf: boolean; request: string; success: number
  responses: Readonly<Record<string, string | null>>
}
type WireInput = {
  path?: Record<string, string>; query?: Record<string, string | number | boolean>
  headers?: Record<string, string>; body?: unknown
}
type Args<K extends BrowserOperation> = Record<string, never> extends Input<K>
  ? [input?: Input<K>] : [input: Input<K>]

export interface MockRequest {
  readonly operation: BrowserOperation
  readonly method: string
  readonly path: string
  readonly input: Readonly<WireInput>
  readonly credentials: 'include'
}
export interface MockResponse { status: number; body?: unknown }
export interface MockTransport {
  readonly mode: 'mock'
  send(request: MockRequest): Promise<MockResponse>
}

export interface LiveTransportBoundary {
  readonly mode: 'live'
  send(request: MockRequest): Promise<MockResponse>
}

export class ContractViolation extends Error {
  constructor(readonly operation: string, readonly phase: 'request' | 'response' | 'event') {
    super('API ' + phase + ' does not match approved contract: ' + operation)
    this.name = 'ContractViolation'
  }
}
export class ApiError extends Error {
  constructor(readonly status: number, readonly problem: Schemas['Error']) {
    // Never include a response's diagnostics or raw input in error logs.
    super(problem.code)
    this.name = 'ApiError'
  }
}
export class MockNotImplemented extends Error {
  constructor(readonly operation: BrowserOperation) {
    super('Mock operation not implemented: ' + operation)
    this.name = 'MockNotImplemented'
  }
}
export class SessionRequired extends Error {
  constructor() { super('Session or CSRF binding required'); this.name = 'SessionRequired' }
}
export class MockUnavailable extends Error {
  constructor() { super('Mock connection unavailable'); this.name = 'MockUnavailable' }
}

function jsonSafe(value: unknown, seen = new Set<object>()): boolean {
  if (value === null || typeof value === 'string' || typeof value === 'boolean') return true
  if (typeof value === 'number') return Number.isFinite(value) && (!Number.isInteger(value) || Number.isSafeInteger(value))
  if (!value || typeof value !== 'object' || seen.has(value)) return false
  seen.add(value)
  const plain = Array.isArray(value) || [Object.prototype, null].includes(Object.getPrototypeOf(value))
  const valid = plain && Object.values(value).every(v => jsonSafe(v, seen))
  seen.delete(value)
  return valid
}

export function operationMetadata(operation: BrowserOperation): Metadata {
  if (!Object.hasOwn(operations, operation)) throw new ContractViolation('unknown operation', 'request')
  return operations[operation]
}
async function matches(validator: string, value: unknown): Promise<boolean> {
  if (!jsonSafe(value)) return false
  const validate = await loadValidator(validator).catch(() => { throw new MockUnavailable() })
  return validate?.(value) === true
}
export async function validateMockRequest(request: MockRequest): Promise<void> {
  const meta = operationMetadata(request.operation)
  if (request.method !== meta.method || request.credentials !== 'include' ||
    !(await matches(meta.request, request.input)) || request.path !== buildPath(meta.path, request.input)) {
    throw new ContractViolation(request.operation, 'request')
  }
}
function buildPath(template: string, input: WireInput): string {
  const path = template.replace(/\{([^}]+)\}/g, (_, key: string) => encodeURIComponent(input.path?.[key] ?? ''))
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(input.query ?? {})) query.set(key, String(value))
  return query.size ? path + '?' + query.toString() : path
}

export async function validateJobProgress(value: unknown): Promise<Schemas['JobProgress']> {
  if (!(await matches('schema_JobProgress', value))) throw new ContractViolation('streamGeneration', 'event')
  return value as Schemas['JobProgress']
}

/** Transport boundary only. No fetch, cookies, network calls, or token persistence in mock mode. */
export class ApiClient {
  constructor(private transport: MockTransport | LiveTransportBoundary, private csrfToken: () => string | undefined = () => undefined) {
    if (transport.mode !== 'mock' && transport.mode !== 'live') throw new Error('Unknown transport')
  }
  async call<K extends BrowserOperation>(operation: K, ...[provided]: Args<K>): Promise<Output<K>> {
    const meta = operationMetadata(operation)
    if (provided !== undefined && (!provided || typeof provided !== 'object' || Array.isArray(provided))) {
      throw new ContractViolation(operation, 'request')
    }
    const input: WireInput = structuredClone((provided ?? {}) as WireInput)
    if (meta.csrf) {
      const csrf = this.csrfToken()
      if (!csrf) throw new SessionRequired()
      input.headers = { ...input.headers, 'X-CSRF-Token': csrf }
    }
    if (!(await matches(meta.request, input))) throw new ContractViolation(operation, 'request')
    const request: MockRequest = { operation, method: meta.method, path: buildPath(meta.path, input), input, credentials: 'include' }
    const response = await this.transport.send(request)
    if (!response || !Object.hasOwn(meta.responses, String(response.status))) throw new ContractViolation(operation, 'response')
    const validator = meta.responses[String(response.status)]
    if (validator === null ? response.body !== undefined : !validator || !(await matches(validator, response.body))) {
      throw new ContractViolation(operation, 'response')
    }
    if (response.status !== meta.success) throw new ApiError(response.status, response.body as Schemas['Error'])
    return response.body as Output<K>
  }
}

export type FailureNotice = { kind: 'validation' | 'auth' | 'forbidden' | 'conflict' | 'rate-limit' | 'unavailable' | 'unsupported' | 'unexpected'; message: string; requestId?: string }
export function failureNotice(error: unknown): FailureNotice {
  if (error instanceof SessionRequired) return { kind: 'auth', message: 'Sign in or refresh your session.' }
  if (error instanceof MockNotImplemented) return { kind: 'unsupported', message: 'This feature is not connected to the mock adapter yet.' }
  if (error instanceof MockUnavailable) return { kind: 'unavailable', message: 'Preview temporarily unavailable. Please retry.' }
  if (error instanceof ApiError) {
    const requestId = error.problem.request_id
    switch (error.status) {
      case 400: case 422: return { kind: 'validation', message: 'Review the request and try again.', requestId }
      case 401: return { kind: 'auth', message: 'Your session is not available. Sign in or refresh.', requestId }
      case 403: return { kind: 'forbidden', message: 'You do not have access to this action.', requestId }
      case 404: return { kind: 'unexpected', message: 'The requested resource is not available.', requestId }
      case 409: {
        const messages: Partial<Record<Schemas['ErrorCode'],string>> = {
          INSUFFICIENT_CREDITS: 'Insufficient demo credits in the selected funding class.',
          QUOTE_EXPIRED: 'The quote expired. Request a new quote.',
          QUOTE_USED: 'This quote was already submitted. Request a new quote.',
          JOB_NOT_CANCELLABLE: 'This job has passed its cancellation boundary.',
          CONCURRENCY_LIMIT: 'Wait for the active demo job to finish.',
          MODEL_UNAVAILABLE: 'The selected model is unavailable.',
          STORAGE_QUOTA_EXCEEDED: 'The demo storage quota is exceeded.',
          BULK_NOT_ALLOWED: 'This model or funding class does not allow that output count.'
        }
        return { kind: 'conflict', message: messages[error.problem.code] ?? 'The request conflicts with current state. Refresh and review before retrying.', requestId }
      }
      case 429: return { kind: 'rate-limit', message: 'Please wait before trying again.', requestId }
      case 500: case 503: return { kind: 'unavailable', message: 'Service temporarily unavailable.', requestId }
    }
  }
  return { kind: 'unexpected', message: 'Something went wrong in the preview. Please retry.' }
}
