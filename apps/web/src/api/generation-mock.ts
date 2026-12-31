import type { MockRequest, MockResponse, Schemas } from './client'
import { fixtureBalance, fixtureId, fixtureModels, fixtureStorage } from './fixtures'
import { imageSizes, sourceMedia } from './image-fixtures'
import { isVideoType, videoSizes, videoDurations, videoSourceMedia } from './video-fixtures'

type Job = Schemas['Job']
type Quote = Schemas['Quote']
type Units = { subscription: number; purchased: number; promotional: number }
type Run = { job: Job; quote: Quote; units: Units; started: number; cancelledAt?: number }
type Failure = { status: number; code: Schemas['ErrorCode']; message: string }
const failure = (status: number, code: Schemas['ErrorCode'], message: string): Failure => ({ status, code, message })
const isFailure = (value: object): value is Failure => 'code' in value && 'status' in value
export const terminalJob = (job: Job) => ['COMPLETED','PARTIALLY_COMPLETED','FAILED','CANCELLED'].includes(job.status)

/** Demonstration ledger and clock-driven jobs, NOT production accounting or inference. */
export class GenerationMock {
  #balance = structuredClone(fixtureBalance)
  #quotes = new Map<string, Quote>()
  readonly projects = new Map<string, Schemas['Project']>()
  readonly projectAssets = new Map<string, Set<string>>()
  #used = new Set<string>()
  #runs = new Map<string, Run>()
  #media = new Map<string, Schemas['Media']>([[sourceMedia.id, structuredClone(sourceMedia)],[videoSourceMedia.id, structuredClone(videoSourceMedia)]])
  #replays = new Map<string, { fingerprint: string; response: MockResponse }>()
  constructor(private now: () => number, private nextId: () => string, private failJobs = false) {}

  #availableMedia(id: string) {
    const media = this.#media.get(id)
    return media && media.status === 'ACTIVE' && (media.expires_at === null || Date.parse(media.expires_at) > this.now()) ? media : undefined
  }
  media() { this.advance(); return [...this.#media.values()].filter(m => this.#availableMedia(m.id)) }
  getMedia(id: string) { this.advance(); return this.#availableMedia(id) }
  setMediaFlag(id:string,flag:'favorite'|'saved',value:boolean) {
    this.advance()
    const media=this.#availableMedia(id)
    if(!media)return false
    media[flag]=value
    return true
  }
  isProjectBusy(id:string) { this.advance();return [...this.#runs.values()].some(r=>!terminalJob(r.job)&&r.quote.input.project_id===id) }
  #reserve(funding: Schemas['FundingClass'], amount: number): Units | Failure {
    const b = this.#balance
    if ((funding === 'PROMOTIONAL' ? b.promotional_available_units : b.paid_available_units) < amount) return failure(409,'INSUFFICIENT_CREDITS','Insufficient demo balance')
    const subscription = funding === 'PAID' ? Math.min(amount, b.subscription_available_units) : 0
    const purchased = funding === 'PAID' ? amount - subscription : 0
    const promotional = funding === 'PROMOTIONAL' ? amount : 0
    b.subscription_available_units -= subscription; b.purchased_available_units -= purchased
    b.paid_available_units -= subscription + purchased; b.promotional_available_units -= promotional
    b.reserved_units += amount
    return { subscription, purchased, promotional }
  }
  #settle(run: Run, restore: boolean) {
    const b = this.#balance, u = run.units
    b.reserved_units -= run.quote.max_credit_units
    if (restore) {
      b.subscription_available_units += u.subscription; b.purchased_available_units += u.purchased
      b.paid_available_units += u.subscription + u.purchased; b.promotional_available_units += u.promotional
    }
  }
  storage(): Schemas['StorageUsage'] {
    this.advance()
    const used = [...this.#media.values()].filter(m => (m.origin === 'GENERATED' || m.saved || [...this.projectAssets.values()].some(ids=>ids.has(m.id))) && this.#availableMedia(m.id)).reduce((n,m)=>n+m.size_bytes,0)
    const reserved = [...this.#runs.values()].filter(r=>!terminalJob(r.job)).reduce((n,r)=>n+r.quote.estimated_storage_bytes,0)
    return {...fixtureStorage,used_bytes:used,reserved_bytes:reserved,over_quota:used+reserved>fixtureStorage.quota_bytes}
  }
  balance() { this.advance(); return structuredClone(this.#balance) }
  jobs() { this.advance(); return [...this.#runs.values()].map(r => r.job).reverse() }

  quote(input: Schemas['GenerationInput']): Quote | Failure {
    this.advance()
    const video=isVideoType(input.generation_type)
    const model = fixtureModels.find(m=>m.available && m.capabilities.some(c=>c.generation_type===input.generation_type) && (!input.model_version_id||input.model_version_id===m.version_id))
    const capability = model?.capabilities.find(c => c.generation_type === input.generation_type)
    if (!capability || !model) return failure(409,'MODEL_UNAVAILABLE','No matching demo capability')
    if (input.output_count > capability.max_outputs) return failure(409,'BULK_NOT_ALLOWED','Output count exceeds demo capability')
    if (input.project_id && !this.projects.has(input.project_id)) return failure(404,'NOT_FOUND','Demo project not found')
    if (!video && (input.duration_ms || input.first_frame_asset_id || input.last_frame_asset_id)) return failure(422,'UNSUPPORTED_PARAMETER','Unsupported image fixture input')
    const upscale = input.generation_type === 'IMAGE_UPSCALE'
    if (!upscale && !input.prompt?.trim()) return failure(422,'VALIDATION_FAILED','Prompt required')
    if (upscale && (input.prompt || input.negative_prompt || input.reference_asset_ids?.length)) return failure(422,'UNSUPPORTED_PARAMETER','Upscale accepts a source, not a new prompt')
    const textOnly = input.generation_type === 'TEXT_TO_IMAGE'||input.generation_type==='TEXT_TO_VIDEO'
    const sourceKind=input.generation_type==='VIDEO_TO_VIDEO'?'VIDEO':'IMAGE'
    if (!textOnly && (!input.source_asset_id || this.#availableMedia(input.source_asset_id)?.kind!==sourceKind)) return failure(422,'VALIDATION_FAILED','Choose a valid fixture source of the required media kind')
    if (textOnly && input.source_asset_id) return failure(422,'UNSUPPORTED_PARAMETER','Source is not valid for text-only creation')
    if (input.reference_asset_ids?.some(id => this.#availableMedia(id)?.kind!=='IMAGE')) return failure(422,'VALIDATION_FAILED','Image reference unavailable')
    if ((input.reference_asset_ids?.length ?? 0) > 1) return failure(422,'UNSUPPORTED_PARAMETER','Demo supports one reference')
    if (input.first_frame_asset_id || input.last_frame_asset_id) {
      if (input.generation_type!=='IMAGE_TO_VIDEO') return failure(422,'UNSUPPORTED_PARAMETER','Frame controls supported by image-to-video fixture only')
      if ([input.first_frame_asset_id,input.last_frame_asset_id].some(id=>id&&this.#availableMedia(id)?.kind!=='IMAGE')) return failure(422,'VALIDATION_FAILED','Frame must be an active image')
    }
    if (video && !videoDurations.some(d=>d===input.duration_ms)) return failure(422,'UNSUPPORTED_PARAMETER','Unsupported fixture duration')
    const videoSize=videoSizes.find(s=>s.width===input.width&&s.height===input.height&&s.ratio===input.aspect_ratio)
    if (video?!videoSize:!imageSizes.some(s => s.width === input.width && s.height === input.height && s.ratio === input.aspect_ratio)) return failure(422,'UNSUPPORTED_PARAMETER','Unsupported fixture resolution')
    const properties = (capability.parameter_schema.properties ?? {}) as Record<string, { type: string; minimum?: number; maximum?: number; enum?: string[] }>
    if (Object.entries(input.parameters).some(([k,v]) => {
      const p = properties[k]
      if(!p)return true
      if(p.type==='string')return typeof v!=='string'||!p.enum?.includes(v)
      return typeof v !== 'number' || !Number.isFinite(v) || (p.type === 'integer' && !Number.isInteger(v)) || v < (p.minimum??-Infinity) || v > (p.maximum??Infinity)
    })) return failure(422,'UNSUPPORTED_PARAMETER','Invalid model-specific parameter')
    const perOutput = video ? (videoSize!.tier==='preview'?500:Math.max(videoSize!.height,videoSize!.width)===1920?2000:1500) + ((input.duration_ms??3000)-3000)/10
      : upscale ? 750 : input.width === 1024 && input.height === 1024 ? 750 : 500
    const outputBytes=video?(videoSize!.tier==='preview'?180000:300000):60000
    const items = Array.from({ length: input.output_count }, (_, output_no) => ({ output_no, credit_units: perOutput }))
    const quote: Quote = { id: this.nextId(), input: structuredClone(input), model_version_id: model.version_id,
      workflow_id: fixtureId(video?(videoSize!.tier==='preview'?32:33):30), pricing_version_id: fixtureId(31), max_credit_units: perOutput * input.output_count,
      items, independent_outputs: capability.independent_outputs, expires_at: new Date(this.now() + 60_000).toISOString(),
      retention_seconds: input.funding_class === 'PROMOTIONAL' ? 86400 : 7 * 86400, estimated_storage_bytes: outputBytes * input.output_count }
    this.#quotes.set(quote.id, quote)
    return quote
  }

  #submit(quoteId: string): Job | Failure {
    this.advance()
    const quote = this.#quotes.get(quoteId)
    if (!quote) return failure(404,'NOT_FOUND','Demo quote not found')
    if (this.#used.has(quote.id)) return failure(409,'QUOTE_USED','Quote already submitted')
    if (Date.parse(quote.expires_at) <= this.now()) return failure(409,'QUOTE_EXPIRED','Demo quote expired')
    if (quote.input.project_id && !this.projects.has(quote.input.project_id)) return failure(409,'STATE_CONFLICT','Demo project no longer exists')
    if ([quote.input.source_asset_id,quote.input.first_frame_asset_id,quote.input.last_frame_asset_id, ...(quote.input.reference_asset_ids ?? [])].some(id => id && !this.#availableMedia(id))) return failure(409,'STATE_CONFLICT','Demo source expired')
    if ([...this.#runs.values()].some(r => !terminalJob(r.job))) return failure(409,'CONCURRENCY_LIMIT','One demo job at a time')
    const storage=this.storage()
    if(storage.used_bytes+storage.reserved_bytes+quote.estimated_storage_bytes>storage.quota_bytes) return failure(409,'STORAGE_QUOTA_EXCEEDED','Demo storage quota exceeded')
    const units = this.#reserve(quote.input.funding_class, quote.max_credit_units)
    if (isFailure(units)) return units
    const job: Job = { id: this.nextId(), quote_id: quote.id, status: 'QUEUED', stage: null, progress_percent: null,
      reserved_credit_units: quote.max_credit_units, charged_credit_units: null, can_cancel: true,
      outputs: quote.items.map(i => ({ output_no: i.output_no, status: 'PENDING', asset_id: null, charged_units: 0 })),
      revision: 1, accepted_at: new Date(this.now()).toISOString(), terminal_at: null, error_code: null }
    this.#used.add(quote.id); this.#runs.set(job.id, { job, quote, units, started: this.now() })
    return job
  }
  #cancel(id: string): Job | Failure {
    this.advance()
    const run = this.#runs.get(id)
    if (!run) return failure(404,'NOT_FOUND','Demo job not found')
    if (!run.job.can_cancel) return failure(409,'JOB_NOT_CANCELLABLE','Cancellation boundary reached')
    run.cancelledAt = this.now()
    this.#transition(run.job,'CANCEL_REQUESTED',null,null,false)
    return run.job
  }
  #transition(job: Job, status: Job['status'], stage: Job['stage'], progress: Job['progress_percent'], canCancel: boolean) {
    if (job.status === status && job.stage === stage && job.progress_percent === progress && job.can_cancel === canCancel) return
    job.status = status; job.stage = stage; job.progress_percent = progress; job.can_cancel = canCancel; job.revision++
  }
  advance() {
    for (const run of this.#runs.values()) {
      const job = run.job
      if (terminalJob(job)) continue
      const now = this.now(), elapsed = now - run.started
      if (run.cancelledAt !== undefined) {
        const since = now - run.cancelledAt
        if (since >= 900) this.#transition(job,'FINALIZING',null,null,false)
        if (since >= 1600) this.#finish(run,'CANCELLED')
      } else {
        // No fabricated percentage while waiting or loading; cancellation only before inference.
        if (elapsed >= 7000) {
          this.#transition(job,'FINALIZING','MODERATING',null,false)
          if (elapsed >= 8500) this.#finish(run,this.failJobs ? 'FAILED' : 'COMPLETED')
        } else if (elapsed >= 3800) this.#transition(job,'IN_PROGRESS','INFERENCE',Math.min(95,25 + Math.floor((elapsed-3800)/50)),false)
        else if (elapsed >= 1800) this.#transition(job,'IN_PROGRESS','LOADING_MODEL',null,true)
        else if (elapsed >= 250) this.#transition(job,'WAITING_FOR_GPU','PROVISIONING',null,true)
      }
    }
  }
  #finish(run: Run, status: 'CANCELLED' | 'FAILED' | 'COMPLETED') {
    const { job, quote } = run, done = status === 'COMPLETED'
    job.outputs = quote.items.map(item => {
      const assetId = done ? this.nextId() : null
      if (assetId) this.#media.set(assetId,{ id: assetId, kind:isVideoType(quote.input.generation_type)?'VIDEO':'IMAGE', origin:'GENERATED',status:'ACTIVE', size_bytes:quote.estimated_storage_bytes/quote.input.output_count,
        expires_at: quote.retention_seconds === null ? null : new Date(this.now()+quote.retention_seconds*1000).toISOString(),
        created_at:new Date(this.now()).toISOString(), favorite:false,saved:true })
      if(assetId&&quote.input.project_id)this.projectAssets.get(quote.input.project_id)?.add(assetId)
      return { output_no:item.output_no, status:done?'SUCCEEDED':status === 'FAILED'?'FAILED':'CANCELLED',asset_id:assetId,charged_units:done?item.credit_units:0 }
    })
    this.#settle(run,!done)
    job.reserved_credit_units=0;job.charged_credit_units=done?quote.max_credit_units:0
    job.terminal_at=new Date(this.now()).toISOString();job.error_code=status === 'FAILED'?'INTERNAL_ERROR':null
    this.#transition(job,status,null,done?100:null,false)
  }

  handle(request: MockRequest, success: (body?: unknown) => MockResponse, error: (status:number,code:Schemas['ErrorCode'],message:string)=>MockResponse): MockResponse {
    this.advance()
    const respond = (result: Job | Quote | Failure) => isFailure(result) ? error(result.status,result.code,result.message) : success(result)
    if (request.operation === 'quoteGeneration') return respond(this.quote(request.input.body as Schemas['GenerationInput']))
    if (request.operation === 'getGeneration') {
      const job = this.#runs.get(request.input.path?.job_id ?? '')?.job
      return job ? success(job) : error(404,'NOT_FOUND','Demo job not found')
    }
    const key = request.operation + ':' + request.input.headers?.['Idempotency-Key']
    const fingerprint=JSON.stringify([request.input.path,request.input.body])
    const prior=this.#replays.get(key)
    if(prior) return prior.fingerprint===fingerprint?structuredClone(prior.response):error(409,'IDEMPOTENCY_CONFLICT','Idempotency key already used for different input')
    const result=request.operation === 'submitGeneration' ? this.#submit((request.input.body as Schemas['SubmitGeneration']).quote_id) : this.#cancel(request.input.path?.job_id ?? '')
    const response=respond(result)
    if(response.status===202)this.#replays.set(key,{ fingerprint,response:structuredClone(response) })
    return response
  }
}
