import { describe, expect, it, vi } from 'vitest'
import { ApiClient, ContractViolation } from './client'
import { LiveTransport, readCsrf } from './live-transport'

const origin = 'https://axora.test'
describe('real identity transport boundary', () => {
  it('sends approved D-104 registration over same-origin HTTPS and does not set browser Origin', async () => {
    const send = vi.fn<typeof fetch>().mockResolvedValue(new Response('{"verification_required":true}', { status: 202, headers: { 'Content-Type': 'application/json' } }))
    const api = new ApiClient(new LiveTransport(origin, send))
    await expect(api.call('createRegistrationRequest', { headers: { Origin: origin }, body: { email: 'test@example.com', password: 'synthetic-passphrase', terms_version: 'test-v1' } })).resolves.toEqual({ verification_required: true })
    const [url, init] = send.mock.calls[0]!
    expect(String(url)).toBe(origin + '/api/v1/auth/registration-requests')
    expect(init).toMatchObject({ credentials: 'include', cache: 'no-store', redirect: 'error', method: 'POST' })
    expect(new Headers(init?.headers).has('Origin')).toBe(false)
  })
  it('binds native browser fetch to its global receiver', async () => {
    const native = vi.fn(function (this: unknown) {
      if (this !== globalThis) throw new TypeError('Illegal invocation')
      return Promise.resolve(new Response('{"verification_required":true}', { status: 202, headers: { 'Content-Type': 'application/json' } }))
    })
    vi.stubGlobal('fetch', native)
    try {
      await expect(new ApiClient(new LiveTransport(origin)).call('createRegistrationRequest', { headers: { Origin: origin }, body: { email: 'test@example.com', password: 'synthetic-passphrase', terms_version: 'test-v1' } })).resolves.toEqual({ verification_required: true })
    } finally { vi.unstubAllGlobals() }
  })
  it('refuses the inactive legacy registration and all business writes; never falls back to mocks', async () => {
    const send = vi.fn<typeof fetch>()
    const api = new ApiClient(new LiveTransport(origin, send))
    await expect(api.call('register', { body: { email: 'test@example.com', password: 'synthetic-passphrase', terms_version: 'test-v1' } })).rejects.toBeInstanceOf(ContractViolation)
    expect(send).not.toHaveBeenCalled()
  })
  it('rejects insecure origins and invalid response bodies', async () => {
    const send = vi.fn<typeof fetch>().mockResolvedValue(new Response('{"verification_required":false}', { status: 202, headers: { 'Content-Type': 'application/json' } }))
    const input = { headers: { Origin: origin }, body: { email: 'test@example.com', password: 'synthetic-passphrase', terms_version: 'test-v1' } }
    await expect(new ApiClient(new LiveTransport(origin, send)).call('createRegistrationRequest', input)).rejects.toBeInstanceOf(ContractViolation)
    await expect(new ApiClient(new LiveTransport('http://axora.test', send)).call('createRegistrationRequest', input)).rejects.toBeInstanceOf(ContractViolation)
    expect(send).toHaveBeenCalledTimes(1)
  })
  it('uses only the single readable CSRF cookie', () => {
    expect(readCsrf('axora_access=private; axora_csrf=abc; axora_refresh=private')).toBe('abc')
    expect(readCsrf('axora_csrf=a; axora_csrf=b')).toBeUndefined()
    expect(readCsrf('axora_access=private')).toBeUndefined()
  })
})
