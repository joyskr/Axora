import type { Schemas } from './client'
import { fixtureId } from './fixture-id'

export const imageSizes = [
  { name: 'Square · 768 × 768', ratio: '1:1', width: 768, height: 768 },
  { name: 'Square · 1024 × 1024', ratio: '1:1', width: 1024, height: 1024 },
  { name: 'Landscape · 1024 × 576', ratio: '16:9', width: 1024, height: 576 },
  { name: 'Portrait · 576 × 1024', ratio: '9:16', width: 576, height: 1024 },
] as const
export const demoSourceId = fixtureId(20)
export const imageParameters = {
  type: 'object', additionalProperties: false, properties: {
    seed: { type: 'integer', minimum: 0, maximum: 2147483647 },
    steps: { type: 'integer', minimum: 10, maximum: 40, default: 20 },
    guidance: { type: 'number', minimum: 1, maximum: 10, default: 5 }
  }
}
export const sourceMedia: Schemas['Media'] = {
  id: demoSourceId, kind: 'IMAGE', origin: 'UPLOAD', status: 'ACTIVE', size_bytes: 25000,
  expires_at: null, created_at: '2026-12-31T00:00:00Z', favorite: false, saved: false
}
