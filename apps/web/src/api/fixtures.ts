import type { Schemas } from './client'

// Deliberately synthetic IDs/values; never commercial offers or live model capabilities.
export const fixtureId = (n: number): string => '018f0000-0000-7000-8000-' + n.toString(16).padStart(12, '0')
export const fixtureUser: Schemas['User'] = {
  id: fixtureId(1), email: 'demo@axora.invalid', display_name: 'Axora Demo', email_verified: true, status: 'ACTIVE'
}
export const fixtureOrg: Schemas['Organization'] = {
  id: fixtureId(2), name: 'Demo workspace', kind: 'PERSONAL', role: 'OWNER'
}
export const fixtureModels: Schemas['Model'][] = [
  {
    id: fixtureId(3), version_id: fixtureId(4), name: 'Demo image capability', version: 'fixture-1',
    available: true, capabilities: [{
      generation_type: 'TEXT_TO_IMAGE', parameter_schema: { type: 'object', properties: {}, additionalProperties: false },
      max_outputs: 1, independent_outputs: true, active_cancellation_supported: false
    }]
  },
  {
    id: fixtureId(5), version_id: fixtureId(6), name: 'Demo video capability (unavailable)', version: 'fixture-1',
    available: false, capabilities: [{
      generation_type: 'TEXT_TO_VIDEO', parameter_schema: { type: 'object', properties: {}, additionalProperties: false },
      max_outputs: 1, independent_outputs: false, active_cancellation_supported: false
    }]
  }
]
export const fixtureBalance: Schemas['Balance'] = {
  paid_available_units: 5000, subscription_available_units: 3000, purchased_available_units: 2000,
  promotional_available_units: 1000, reserved_units: 0, frozen_units: 0
}
export const fixtureStorage: Schemas['StorageUsage'] = {
  used_bytes: 0, reserved_bytes: 0, quota_bytes: 1000000, over_quota: false, grace_deadline: null
}
export const fixturePreferences: Schemas['Preferences'] = { theme: 'DARK', locale: 'en-IN' }
