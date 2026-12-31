import { ApiClient, MockNotImplemented, operationMetadata, validateMockRequest } from './client'
import type { BrowserOperation, MockRequest, MockResponse, MockTransport, Schemas } from './client'
import { fixtureId, fixtureModels, fixtureOrg, fixturePreferences, fixtureUser } from './fixtures'
import { BillingMock,billingOperations } from './billing-mock'
import { mediaOperations } from './media-mock'
import { GenerationMock } from './generation-mock'
import { SessionController } from './session'

const mockOperations = [
  'login', 'verifyMfa', 'refresh', 'logout', 'getAccount', 'getPreferences', 'setPreferences',
  'listOrganizations', 'getOrganization', 'listModels', 'getModel', 'getCreditBalance', 'getStorageUsage',
  'listGenerations', 'listProjects', 'listLibrary', 'listMedia', 'listFavorites', 'listPresets',
  'quoteGeneration', 'submitGeneration', 'getGeneration', 'cancelGeneration', 'getMedia',
  'createProject','getProject','renameProject','deleteProject','listProjectAssets','linkProjectAsset','unlinkProjectAsset',
  'favoriteMedia','unfavoriteMedia','saveLibrary','unsaveLibrary','createPreset','updatePreset','deletePreset',
  ...billingOperations,...mediaOperations,'updateAccount','listSessions','previewDeletion',
] as const satisfies readonly BrowserOperation[]
export const implementedMockOperations: readonly BrowserOperation[] = Object.freeze(mockOperations)

/** Synthetic credentials accepted only by this in-memory mock. Never use real credentials here. */
export const demoLogin: Schemas['Login'] = { email: fixtureUser.email, password: 'synthetic-demo-only' }
export const demoMfaCode = '000000'

type MockOptions = { requireMfa?: boolean; now?: () => number; unavailable?: boolean; failJobs?: boolean }
export class FixtureTransport implements MockTransport {
  readonly mode = 'mock' as const
  #user=structuredClone(fixtureUser)
  #sessionCreated=0
  #billing:BillingMock
  #session: Schemas['AuthenticatedSession'] | null = null
  #challenge: string | null = null
  #preferences = structuredClone(fixturePreferences)
  #requestCount = 100
  #now: () => number
  #requireMfa: boolean
  #unavailable: boolean
  #generation: GenerationMock
  #presets = new Map<string,Schemas['Preset']>()
  #workspaceReplays = new Map<string,{fingerprint:string;response:MockResponse}>()
  constructor(options: MockOptions = {}) {
    this.#now = options.now ?? Date.now
    this.#requireMfa = options.requireMfa ?? false
    this.#unavailable = options.unavailable ?? false
    this.#generation = new GenerationMock(this.#now, () => fixtureId(this.#requestCount++), options.failJobs)
    this.#billing=new BillingMock(this.#now,()=>fixtureId(this.#requestCount++),this.#generation)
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
      mfa_required: false, user: structuredClone(this.#user), organization: structuredClone(fixtureOrg),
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

  simulateUploadTransfer(grant:Schemas['UploadGrant'],metadata:Schemas['UploadInit']){
    if(!this.#session||Date.parse(this.#session.expires_at)<=this.#now())throw Error('Demo session unavailable')
    this.#generation.advance()
    this.#generation.mediaRegistry.transfer(grant,metadata)
  }
  async send(request: MockRequest): Promise<MockResponse> {
    await validateMockRequest(request)
    const { operation, input } = request
    if (!implementedMockOperations.includes(operation) && !operation.startsWith('admin')) throw new MockNotImplemented(operation)
    if (this.#unavailable) return this.#error(503, 'TEMPORARILY_UNAVAILABLE', 'Synthetic service unavailable')
    const meta = operationMetadata(operation)
    if (meta.auth !== 'none') {
      const expiration = meta.auth === 'refreshCookie' ? this.#session?.refresh_expires_at : this.#session?.expires_at
      if (!this.#session || expiration === undefined || Date.parse(expiration) <= this.#now()) return this.#error(401, 'AUTH_REQUIRED', 'Demo session expired or absent')
      if (meta.csrf && input.headers?.['X-CSRF-Token'] !== this.#session.csrf_token) return this.#error(403, 'FORBIDDEN', 'Demo CSRF binding rejected')
      if (input.path?.org_id && input.path.org_id !== this.#session.organization.id) return this.#error(403, 'FORBIDDEN', 'Demo organization scope rejected')
    }
    if(operation.startsWith('admin'))return this.#error(403,'FORBIDDEN','Customer demo session has no platform role')
    const success = (body?: unknown) => this.#success(operation, body)
    const page = <T>(items: T[]) => {
      const result = this.#page(items, input)
      return 'status' in result ? result : success(result)
    }

    if((mediaOperations as readonly BrowserOperation[]).includes(operation))return this.#generation.mediaRegistry.handle(request,success,(status,code,message)=>this.#error(status,code,message),this.#generation.storage(),id=>[...this.#generation.projectAssets.values()].some(ids=>ids.has(id)))
    if((billingOperations as readonly BrowserOperation[]).includes(operation))return this.#billing.handle(request,success,(status,code,message)=>this.#error(status,code,message),page)
    switch (operation) {
      case 'login': {
        const body = input.body as Schemas['Login']
        if (body.email !== demoLogin.email || body.password !== demoLogin.password) return this.#error(401, 'AUTH_REQUIRED', 'Only synthetic demo credentials are accepted')
        // A new demo login replaces the prior demo session; MFA issues no authenticated state.
        this.#session = null
        this.#sessionCreated=this.#now()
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
      case 'getAccount': return success(this.#user)
      case 'updateAccount': {const body=input.body as Schemas['ProfileUpdate'];if(body.display_name!==undefined){if(!body.display_name.trim())return this.#error(422,'VALIDATION_FAILED','Display name required');this.#user.display_name=body.display_name.trim()}return success(this.#user)}
      case 'listSessions': return page([{id:fixtureId(67),created_at:new Date(this.#sessionCreated).toISOString(),expires_at:this.#session!.refresh_expires_at,current:true,revoked_at:null}])
      case 'previewDeletion': {const subscription=this.#billing.subscription();return success({wallet:this.#generation.balance(),active_jobs:this.#generation.jobs().filter(j=>!['COMPLETED','PARTIALLY_COMPLETED','CANCELLED','FAILED'].includes(j.status)).length,active_subscription:subscription.status==='ACTIVE',media_bytes:this.#generation.storage().used_bytes,warning:'Demo only. Verified deletion deactivates for 30 days before irreversible cleanup. No immediate deletion or voluntary monetary refund.'})}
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
      case 'listProjects': return page([...this.#generation.projects.values()])
      case 'listLibrary': return page(this.#generation.media().filter(m=>m.saved))
      case 'listFavorites': return page(this.#generation.media().filter(m=>m.favorite))
      case 'listPresets': return page([...this.#presets.values()])
      case 'createProject': case 'linkProjectAsset': {
        const key=operation+':'+input.headers?.['Idempotency-Key'],fingerprint=JSON.stringify([input.path,input.body]),prior=this.#workspaceReplays.get(key)
        if(prior)return prior.fingerprint===fingerprint?structuredClone(prior.response):this.#error(409,'IDEMPOTENCY_CONFLICT','Demo key already used')
        let result:MockResponse
        if(operation==='createProject'){
          const name=(input.body as Schemas['ProjectWrite']).name.trim()
          if(!name)return this.#error(422,'VALIDATION_FAILED','Project name required')
          const project={id:fixtureId(this.#requestCount++),name,created_at:new Date(this.#now()).toISOString()}
          this.#generation.projects.set(project.id,project);this.#generation.projectAssets.set(project.id,new Set())
          result=success(project)
        }else{
          const assets=this.#generation.projectAssets.get(input.path?.project_id??''),id=(input.body as Schemas['AssetLink']).asset_id
          if(!assets||!this.#generation.activeMedia(id))return this.#error(404,'NOT_FOUND','Project or active media unavailable')
          if(this.#generation.associationError(id))return this.#error(409,'STORAGE_QUOTA_EXCEEDED','Demo storage quota exceeded')
          if(!assets.has(id))this.#generation.linkMedia(id)
          assets.add(id);result=success()
        }
        this.#workspaceReplays.set(key,{fingerprint,response:structuredClone(result)})
        return result
      }
      case 'getProject': case 'renameProject': case 'deleteProject': case 'listProjectAssets': case 'unlinkProjectAsset': {
        const id=input.path?.project_id??'',project=this.#generation.projects.get(id),assets=this.#generation.projectAssets.get(id)
        if(!project||!assets)return this.#error(404,'NOT_FOUND','Demo project not found')
        if(operation==='getProject')return success(project)
        if(operation==='renameProject'){
          const name=(input.body as Schemas['ProjectWrite']).name.trim()
          if(!name)return this.#error(422,'VALIDATION_FAILED','Project name required')
          project.name=name;return success(project)
        }
        if(operation==='deleteProject'){
          if(this.#generation.isProjectBusy(id))return this.#error(409,'STATE_CONFLICT','Wait for the active demo project job')
          this.#generation.projects.delete(id);this.#generation.projectAssets.delete(id);return success()
        }
        if(operation==='listProjectAssets')return page(this.#generation.media().filter(m=>assets.has(m.id)))
        assets.delete(input.path?.asset_id??'');return success()
      }
      case 'favoriteMedia': case 'unfavoriteMedia': case 'saveLibrary': case 'unsaveLibrary': {
        const flag=operation==='favoriteMedia'||operation==='unfavoriteMedia'?'favorite':'saved'
        if(operation==='saveLibrary'&&this.#generation.associationError(input.path?.asset_id??'')==='STORAGE_QUOTA_EXCEEDED')return this.#error(409,'STORAGE_QUOTA_EXCEEDED','Demo storage quota exceeded')
        return this.#generation.setMediaFlag(input.path?.asset_id??'',flag,operation==='favoriteMedia'||operation==='saveLibrary')?success():this.#error(404,'NOT_FOUND','Active demo media unavailable')
      }
      case 'createPreset': case 'updatePreset': case 'deletePreset': {
        const id=input.path?.preset_id??''
        if(operation!=='createPreset'&&!this.#presets.has(id))return this.#error(404,'NOT_FOUND','Demo preset not found')
        if(operation==='deletePreset'){this.#presets.delete(id);return success()}
        const body=input.body as Schemas['PresetWrite']
        if(!body.name.trim())return this.#error(422,'VALIDATION_FAILED','Preset name required')
        const preset={id:operation==='createPreset'?fixtureId(this.#requestCount++):id,name:body.name.trim(),settings:structuredClone(body.settings)}
        this.#presets.set(preset.id,preset);return success(preset)
      }
      default: throw new MockNotImplemented(operation)
    }
  }
}

export function createMockApi(options: MockOptions = {}) {
  const transport = new FixtureTransport(options)
  const api: ApiClient = new ApiClient(transport, () => session.csrfToken())
  const session: SessionController = new SessionController(api)
  return { api, session, simulateUploadTransfer:(grant:Schemas['UploadGrant'],metadata:Schemas['UploadInit'])=>transport.simulateUploadTransfer(grant,metadata) }
}
