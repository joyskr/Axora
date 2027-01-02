import { describe, expect, it } from 'vitest'
import { ApiClient, ApiError, ContractViolation, failureNotice, MockNotImplemented, SessionRequired, validateJobProgress } from './client'
import type { BrowserOperation, MockRequest, MockTransport, Schemas } from './client'
import { operations } from './generated/contract'
import { createMockApi, demoLogin, demoMfaCode, FixtureTransport, implementedMockOperations } from './mock'
import { fixtureId, fixtureOrg, fixtureUser } from './fixtures'

const path = { org_id: fixtureOrg.id }
const quoteInput: Schemas['GenerationInput'] = {
  generation_type: 'TEXT_TO_IMAGE', funding_class: 'PROMOTIONAL', selection_mode: 'AUTO', output_count: 1, parameters: {}
}
function transport(send: MockTransport['send']): MockTransport { return { mode: 'mock', send } }

describe('frozen browser allowlist and contract', () => {
  it('contains 127 baseline and D-104 browser paths and no internal or webhook entry', () => {
    expect(Object.keys(operations)).toHaveLength(127)
    for (const [name, metadata] of Object.entries(operations)) {
      expect(metadata.path).toMatch(/^\/api\/v1\//)
      expect(metadata.path).not.toContain('/webhooks/')
      if (name !== 'createRegistrationRequest') expect((metadata.responses as Record<string, string>)['401']).toBe('schema_Error')
      expect(metadata.responses['503']).toBe('schema_Error')
      expect(name).not.toBe('paymentWebhook')
    }
  })
  it('rejects unknown operation IDs even if a caller evades TypeScript', async () => {
    const client = new ApiClient(transport(async () => { throw new Error('must not be called') }))
    await expect(client.call('workerClaim' as BrowserOperation)).rejects.toBeInstanceOf(ContractViolation)
  })
  it('encodes the exact path and opaque cursor; never sends auth headers or invented URLs', async () => {
    let captured: MockRequest | undefined
    const client = new ApiClient(transport(async request => { captured = request; return { status: 200, body: { items: [], next_cursor: null } } }))
    await client.call('listModels', { path, query: { cursor: 'a&b=/x', limit: 10 } })
    expect(captured?.path).toBe('/api/v1/organizations/' + path.org_id + '/models?cursor=a%26b%3D%2Fx&limit=10')
    expect(captured?.credentials).toBe('include')
    expect(captured?.input.headers).toBeUndefined()
  })
  it('validates UUIDv7, limits, request body keys, and required idempotency header', async () => {
    const client = new ApiClient(transport(async () => { throw new Error('must not send invalid request') }), () => 'valid-mock-csrf')
    await expect(client.call('getOrganization', { path: { org_id: 'demo' } })).rejects.toBeInstanceOf(ContractViolation)
    await expect(client.call('listModels', { path, query: { limit: 101 } })).rejects.toBeInstanceOf(ContractViolation)
    await expect(client.call('submitGeneration', { path, headers: { 'Idempotency-Key': 'short' }, body: { quote_id: fixtureId(9) } })).rejects.toBeInstanceOf(ContractViolation)
    // @ts-expect-error required Idempotency-Key missing
    await expect(client.call('submitGeneration', { path, body: { quote_id: fixtureId(9) } })).rejects.toBeInstanceOf(ContractViolation)
    // @ts-expect-error extra key not present in frozen schema
    await expect(client.call('quoteGeneration', { path, body: { ...quoteInput, video_upscale: true } })).rejects.toBeInstanceOf(ContractViolation)
  })
  it('enforces schema conditional rules for promotional output count and manual model choice', async () => {
    const client = new ApiClient(transport(async () => { throw new Error('must not call mock') }), () => 'valid-mock-csrf')
    await expect(client.call('quoteGeneration', { path, body: { ...quoteInput, output_count: 2 } })).rejects.toBeInstanceOf(ContractViolation)
    await expect(client.call('quoteGeneration', { path, body: { ...quoteInput, selection_mode: 'MANUAL' } })).rejects.toBeInstanceOf(ContractViolation)
    // @ts-expect-error VIDEO_UPSCALE is not an approved generation type
    await expect(client.call('quoteGeneration', { path, body: { ...quoteInput, generation_type: 'VIDEO_UPSCALE' } })).rejects.toBeInstanceOf(ContractViolation)
  })
  it('uses exact success HTTP status and rejects malformed response, unsafe int64 and unexpected body on 204', async () => {
    const badStatus = new ApiClient(transport(async () => ({ status: 201, body: fixtureUser })))
    await expect(badStatus.call('getAccount')).rejects.toBeInstanceOf(ContractViolation)
    const badPayload = new ApiClient(transport(async () => ({ status: 200, body: { ...fixtureUser, access_token: 'not-allowed' } })))
    await expect(badPayload.call('getAccount')).rejects.toBeInstanceOf(ContractViolation)
    const unsafe = new ApiClient(transport(async () => ({ status: 200, body: { used_bytes: Number.MAX_SAFE_INTEGER + 1, reserved_bytes: 0, quota_bytes: 1, over_quota: true, grace_deadline: null } })))
    await expect(unsafe.call('getStorageUsage', { path })).rejects.toBeInstanceOf(ContractViolation)
    const logout = new ApiClient(transport(async () => ({ status: 204, body: {} })), () => 'demo-token')
    await expect(logout.call('logout')).rejects.toBeInstanceOf(ContractViolation)
  })
  it('validates SSE JobProgress payloads without claiming a streaming transport', async () => {
    const valid: Schemas['JobProgress'] = { job_id: fixtureId(12), revision: 2, status: 'WAITING_FOR_GPU', stage: null, progress_percent: null, occurred_at: '2026-12-31T12:00:00Z' }
    expect(await validateJobProgress(valid)).toEqual(valid)
    await expect(validateJobProgress({ ...valid, progress_percent: 101 })).rejects.toBeInstanceOf(ContractViolation)
    await expect(validateJobProgress({ ...valid, status: 'RUNNING' })).rejects.toBeInstanceOf(ContractViolation)
  })
  it('rejects invalid structured error bodies instead of presenting malformed diagnostic data', async () => {
    const client = new ApiClient(transport(async () => ({ status: 401, body: { error: 'invalid' } })))
    await expect(client.call('getAccount')).rejects.toBeInstanceOf(ContractViolation)
  })
})

describe('mock-only session and scoped fixture adapter', () => {
  it('returns a validated 401 for anonymous access and requires CSRF for mutations', async () => {
    const { api } = createMockApi()
    await expect(api.call('getAccount')).rejects.toMatchObject({ status: 401, problem: { code: 'AUTH_REQUIRED' } })
    await expect(api.call('setPreferences', { body: { theme: 'LIGHT', locale: 'en-IN' } })).rejects.toBeInstanceOf(SessionRequired)
  })
  it('starts an authenticated demo session with no JWT or CSRF in UI snapshot', async () => {
    const { api, session } = createMockApi()
    const state = await session.login(demoLogin)
    expect(state.status).toBe('authenticated')
    expect(JSON.stringify(state)).not.toContain('csrf_token')
    expect(JSON.stringify(state)).not.toContain('access_token')
    expect(await api.call('getAccount')).toEqual(fixtureUser)
    const orgs = await api.call('listOrganizations')
    expect(orgs.items).toEqual([fixtureOrg])
    expect(await api.call('getOrganization', { path })).toEqual(fixtureOrg)
    const balance = await api.call('getCreditBalance', { path })
    expect(balance.paid_available_units).toBe(balance.subscription_available_units + balance.purchased_available_units)
    expect(balance.promotional_available_units).toBeGreaterThan(0)
    expect((await api.call('getStorageUsage', { path })).used_bytes).toBe(0)
    expect(await api.call('getPreferences')).toEqual({ theme: 'DARK', locale: 'en-IN' })
    expect(await api.call('setPreferences', { body: { theme: 'SYSTEM', locale: 'en-IN' } })).toEqual({ theme: 'SYSTEM', locale: 'en-IN' })
    expect((await api.call('getPreferences')).theme).toBe('SYSTEM')
  })
  it('returns MFA challenge without authenticating; invalid code rejected; success binds session', async () => {
    const { api, session } = createMockApi({ requireMfa: true })
    expect((await session.login(demoLogin)).status).toBe('mfa-required')
    expect(session.csrfToken()).toBeUndefined()
    await expect(api.call('listOrganizations')).rejects.toMatchObject({ status: 401 })
    await expect(session.verifyMfa('bad')).rejects.toMatchObject({ status: 401 })
    expect((await session.verifyMfa(demoMfaCode)).status).toBe('authenticated')
    expect(session.csrfToken()).toBeTruthy()
    await expect(session.verifyMfa(demoMfaCode)).rejects.toBeInstanceOf(SessionRequired)
  })
  it('rejects non-demo login rather than accepting real credentials', async () => {
    const { session } = createMockApi()
    await expect(session.login({ email: 'invalid@axora.invalid', password: 'not-demo' })).rejects.toMatchObject({ status: 401 })
    expect(session.snapshot().status).toBe('signed-out')
  })
  it('handles refresh coalescing and CSRF rotation; old binding forbidden', async () => {
    const server = new FixtureTransport()
    let csrf: string | undefined
    const api = new ApiClient(server, () => csrf)
    const login = await api.call('login', { body: demoLogin })
    if (login.mfa_required) throw new Error('unexpected challenge')
    csrf = login.csrf_token
    const oldToken = csrf
    csrf = (await api.call('refresh')).csrf_token
    expect(csrf).not.toBe(oldToken)
    const stale = new ApiClient(server, () => oldToken)
    await expect(stale.call('setPreferences', { body: { theme: 'LIGHT', locale: 'en-IN' } })).rejects.toMatchObject({ status: 403 })
    const controller = createMockApi()
    await controller.session.login(demoLogin)
    const original = controller.session.csrfToken()
    const a = controller.session.refresh(), b = controller.session.refresh()
    expect(a).toBe(b)
    expect((await a).status).toBe('authenticated')
    expect(controller.session.csrfToken()).not.toBe(original)
  })
  it('refreshes expired access within the refresh window, clears expired refresh and logs out', async () => {
    let now = Date.parse('2026-12-31T10:00:00Z')
    const { api, session } = createMockApi({ now: () => now })
    await session.login(demoLogin)
    now += 16 * 60_000
    await expect(api.call('getAccount')).rejects.toMatchObject({ status: 401 })
    await session.refresh()
    expect(await api.call('getAccount')).toEqual(fixtureUser)
    now += 24 * 60 * 60_000
    await expect(session.refresh()).rejects.toMatchObject({ status: 401 })
    expect(session.snapshot().status).toBe('signed-out')
    await session.login(demoLogin)
    expect((await session.logout()).status).toBe('signed-out')
    expect(session.csrfToken()).toBeUndefined()
    await expect(api.call('getAccount')).rejects.toMatchObject({ status: 401 })
  })
  it('enforces scope and distinct instance isolation', async () => {
    const a = createMockApi(), b = createMockApi()
    await a.session.login(demoLogin)
    await expect(a.api.call('getOrganization', { path: { org_id: fixtureId(499) } })).rejects.toMatchObject({ status: 403 })
    await expect(b.api.call('getAccount')).rejects.toMatchObject({ status: 401 })
    await a.api.call('setPreferences', { body: { theme: 'LIGHT', locale: 'en-IN' } })
    await b.session.login(demoLogin)
    expect((await b.api.call('getPreferences')).theme).toBe('DARK')
  })
  it('supports model catalog pagination and rejects unknown cursors/model IDs', async () => {
    const { api, session } = createMockApi()
    await session.login(demoLogin)
    const first = await api.call('listModels', { path, query: { limit: 1 } })
    expect(first.items).toHaveLength(1)
    expect(first.next_cursor).not.toBeNull()
    const second = await api.call('listModels', { path, query: { cursor: first.next_cursor!, limit: 1 } })
    expect(second.items).toHaveLength(1)
    expect(second.next_cursor).toBeNull()
    expect(await api.call('getModel', { path: { ...path, model_version_id: second.items[0]!.version_id } })).toEqual(second.items[0])
    await expect(api.call('listModels', { path, query: { cursor: 'unknown' } })).rejects.toMatchObject({ status: 400 })
    await expect(api.call('getModel', { path: { ...path, model_version_id: fixtureId(900) } })).rejects.toMatchObject({ status: 404 })
  })
  it('returns schema-valid empty states and explicitly rejects unimplemented billing operations', async () => {
    const { api, session } = createMockApi()
    await session.login(demoLogin)
    for (const operation of ['listGenerations','listProjects','listLibrary','listFavorites','listPresets'] as const) {
      expect(await api.call(operation, { path })).toEqual({ items: [], next_cursor: null })
    }
    expect((await api.call('listMedia', { path })).items).toHaveLength(2)
    await expect(api.call('listAppeals', { path })).rejects.toBeInstanceOf(MockNotImplemented)
    expect(implementedMockOperations).toHaveLength(59)
  })
  it('presents sanitized errors and explicit temporary unavailable state', async () => {
    const { session } = createMockApi({ unavailable: true })
    try { await session.login(demoLogin); throw new Error('expected unavailable') }
    catch (error) {
      expect(error).toBeInstanceOf(ApiError)
      expect(failureNotice(error)).toMatchObject({ kind: 'unavailable', requestId: expect.stringMatching(/^018f/) })
      expect(failureNotice(error).message).not.toContain('Synthetic')
    }
  })
})
