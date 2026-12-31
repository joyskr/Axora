import { ApiClient,operationMetadata,validateMockRequest } from './client'
import type { BrowserOperation,MockRequest,MockResponse,MockTransport,Schemas } from './client'
import { SessionController } from './session'
import { fixtureId } from './fixtures'
import { adminFixtures } from './admin-fixtures'
import { adminPermissions,adminRoles } from './admin-permissions'
import type { AdminOperation,AdminRole } from './admin-permissions'

export const adminReadOperations=['adminAnalytics','adminAppeals','adminAudit','adminChargebacks','adminListCreditPacks','adminDeletions','adminListGpuBudgets','adminListGpuProviders','adminJobs','adminListModels','adminListModerationPolicies','adminModerationCases','adminListPlans','adminListPricing','adminListPromotions','adminReconciliation','adminRefunds','adminListRetention','adminListTaxRules','adminUsers','adminWorkers'] as const satisfies readonly AdminOperation[]
export const adminStagedOperations=['adminCancelJob','adminReviewCase','adminReviewAppeal','adminFeatureFlag','adminCreatePricing','adminCreateGpuBudgets','adminCreatePlans'] as const satisfies readonly AdminOperation[]
export const adminPreviewLogin:Schemas['Login']={email:'admin-demo@axora.invalid',password:'synthetic-admin-preview'}
export const adminPreviewMfa='000000'
const actor=fixtureId(2900)
type Persona='COMBINED'|AdminRole
/** Separate synthetic staff transport. It never sees customer fixtures or sends network requests. */
export class AdminPreviewTransport implements MockTransport{
  readonly mode='mock' as const
  #roles:readonly AdminRole[]
  #session:Schemas['AuthenticatedSession']|null=null
  #challenge:string|null=null
  #counter=3000
  #data:ReturnType<typeof adminFixtures>
  #replays=new Map<string,{fingerprint:string;response:MockResponse}>()
  #flags=new Map<string,boolean>([['demo_video_preview',true],['demo_bulk_preview',true]])
  constructor(persona:Persona='COMBINED',private now=Date.now){
    this.#roles=persona==='COMBINED'?adminRoles:adminRoles.includes(persona)?[persona]:[]
    this.#data=adminFixtures(now())
  }
  #id(){return fixtureId(this.#counter++)}
  #error(status:number,code:Schemas['ErrorCode'],message:string):MockResponse{return {status,body:{code,message,details:{},request_id:this.#id()} satisfies Schemas['Error']}}
  #auth(refreshExpiry?:string):Schemas['AuthenticatedSession']{
    return this.#session={mfa_required:false,user:{id:actor,email:adminPreviewLogin.email,display_name:'Synthetic staff preview',email_verified:true,status:'ACTIVE'},organization:{id:fixtureId(2901),name:'Isolated admin preview',kind:'PERSONAL',role:'OWNER'},expires_at:new Date(Math.min(this.now()+900000,refreshExpiry?Date.parse(refreshExpiry):Infinity)).toISOString(),refresh_expires_at:refreshExpiry??new Date(this.now()+86400000).toISOString(),csrf_token:'synthetic-admin-csrf-'+crypto.randomUUID()}
  }
  #audit(action:string,target_id:string,reason:string){this.#data.audit.unshift({id:this.#id(),action,actor_id:actor,target_id,reason,occurred_at:new Date(this.now()).toISOString()})}
  async send(request:MockRequest):Promise<MockResponse>{
    await validateMockRequest(request)
    const {operation,input}=request,meta=operationMetadata(operation)
    const success=(body?:unknown):MockResponse=>({status:meta.success,...(body===undefined?{}:{body:structuredClone(body)})})
    const error=(status:number,code:Schemas['ErrorCode'],message:string)=>this.#error(status,code,message)
    const page=<T>(items:T[])=>{
      const limit=Number(input.query?.limit??25),cursor=input.query?.cursor,offset=cursor===undefined?0:typeof cursor==='string'&&/^fixture:[0-9]+$/.test(cursor)?Number(cursor.slice(8)):-1
      if(!Number.isSafeInteger(offset)||offset<0||offset>items.length)return error(400,'INVALID_REQUEST','Unknown preview cursor')
      return success({items:items.slice(offset,offset+limit),next_cursor:offset+limit<items.length?'fixture:'+(offset+limit):null})
    }
    if(operation==='login'){
      const body=input.body as Schemas['Login']
      if(body.email!==adminPreviewLogin.email||body.password!==adminPreviewLogin.password)return error(401,'AUTH_REQUIRED','Synthetic admin preview credentials required')
      this.#session=null;this.#challenge=this.#id();return success({mfa_required:true,mfa_challenge_id:this.#challenge})
    }
    if(operation==='verifyMfa'){
      const body=input.body as Schemas['MfaVerify']
      if(!this.#challenge||body.challenge_id!==this.#challenge||body.code!==adminPreviewMfa)return error(401,'AUTH_REQUIRED','Synthetic MFA challenge rejected')
      this.#challenge=null;return success(this.#auth())
    }
    const expires=meta.auth==='refreshCookie'?this.#session?.refresh_expires_at:this.#session?.expires_at
    if(!this.#session||!expires||Date.parse(expires)<=this.now())return error(401,'AUTH_REQUIRED','Synthetic MFA session required')
    if(meta.csrf&&input.headers?.['X-CSRF-Token']!==this.#session.csrf_token)return error(403,'FORBIDDEN','Synthetic CSRF mismatch')
    if(operation==='refresh')return success(this.#auth(this.#session.refresh_expires_at))
    if(operation==='logout'){this.#session=null;this.#challenge=null;return success()}
    const role=adminPermissions[operation as AdminOperation]
    if(!role||!this.#roles.includes(role))return error(403,'FORBIDDEN','Synthetic persona lacks required operation scope')
    if(!(adminReadOperations as readonly BrowserOperation[]).includes(operation)&&!(adminStagedOperations as readonly BrowserOperation[]).includes(operation))return error(403,'FORBIDDEN','This administrative action is disabled in the preview')
    const d=this.#data
    const key=input.headers?.['Idempotency-Key'],replayKey=operation+':'+key,fingerprint=JSON.stringify([input.path,input.body])
    if(key){const prior=this.#replays.get(replayKey);if(prior)return prior.fingerprint===fingerprint?structuredClone(prior.response):error(409,'IDEMPOTENCY_CONFLICT','Synthetic key already used')}
    const staged=(body:unknown,target:string,reason:string)=>{
      this.#audit('PREVIEW_'+operation,target,reason)
      const response=success(body)
      if(key)this.#replays.set(replayKey,{fingerprint,response:structuredClone(response)})
      return response
    }
    switch(operation){
      case 'adminJobs':return page(d.jobs)
      case 'adminWorkers':return page(d.workers)
      case 'adminUsers':return page(d.users)
      case 'adminListModels':return page(d.models)
      case 'adminListPricing':return page(d.pricing)
      case 'adminListCreditPacks':return page(d.packs)
      case 'adminListPromotions':return page(d.promotions)
      case 'adminListPlans':return page(d.plans)
      case 'adminListGpuBudgets':return page(d.budgets)
      case 'adminListGpuProviders':return page(d.providers)
      case 'adminListRetention':return page(d.retention)
      case 'adminListTaxRules':return page(d.taxes)
      case 'adminListModerationPolicies':return page(d.policies)
      case 'adminModerationCases':return page(d.cases)
      case 'adminAppeals':return page(d.appeals)
      case 'adminDeletions':return page(d.deletions)
      case 'adminReconciliation':return page(d.reconciliation)
      case 'adminRefunds':case 'adminChargebacks':return page([])
      case 'adminAudit':return page(d.audit)
      case 'adminAnalytics':return success({from:new Date(this.now()-86400000).toISOString(),to:new Date(this.now()).toISOString(),metrics:{demo_jobs:d.jobs.length,completed:d.jobs.filter(j=>j.status==='COMPLETED').length,failed:d.jobs.filter(j=>j.status==='FAILED').length,awaiting_review:d.cases.filter(c=>c.status==='OPEN').length,verified_revenue_minor:0,verified_gpu_expenditure_minor:0}})
      case 'adminCancelJob':{
        const job=d.jobs.find(j=>j.id===input.path?.job_id),reason=(input.body as Schemas['Reason']).reason.trim()
        if(!job)return error(404,'NOT_FOUND','Synthetic job unavailable')
        if(!reason)return error(422,'VALIDATION_FAILED','Review reason required')
        if(!job.can_cancel||['FINALIZING','COMPLETED','FAILED','CANCELLED'].includes(job.status))return error(409,'JOB_NOT_CANCELLABLE','Synthetic cancellation boundary reached')
        job.status='CANCEL_REQUESTED';job.can_cancel=false;job.stage=null;job.progress_percent=null;job.revision++
        return staged(job,job.id,reason)
      }
      case 'adminReviewCase':case 'adminReviewAppeal':{
        const body=input.body as Schemas['ReviewWrite'],reason=body.reason.trim()
        if(!reason)return error(422,'VALIDATION_FAILED','Review reason required')
        if(operation==='adminReviewCase'){
          const row=d.cases.find(c=>c.id===input.path?.case_id)
          if(!row)return error(404,'NOT_FOUND','Synthetic case unavailable')
          if(row.status==='RESOLVED')return error(409,'STATE_CONFLICT','Synthetic case already reviewed')
          if(body.decision!=='ALLOW'&&body.decision!=='BLOCK')return error(422,'VALIDATION_FAILED','Case decision must be allow or block')
          row.status='RESOLVED';row.outcome=body.decision;return staged(row,row.id,reason)
        }
        const row=d.appeals.find(a=>a.id===input.path?.appeal_id)
        if(!row)return error(404,'NOT_FOUND','Synthetic appeal unavailable')
        if(row.status==='UPHELD'||row.status==='OVERTURNED')return error(409,'STATE_CONFLICT','Synthetic appeal already reviewed')
        if(body.decision!=='UPHOLD'&&body.decision!=='OVERTURN')return error(422,'VALIDATION_FAILED','Appeal decision must be uphold or overturn')
        row.status=body.decision==='UPHOLD'?'UPHELD':'OVERTURNED';return staged(row,row.id,reason)
      }
      case 'adminFeatureFlag':{
        const name=input.path?.key??'',body=input.body as Schemas['FeatureFlagWrite']
        if(!this.#flags.has(name))return error(404,'NOT_FOUND','Only isolated demo flags may be staged')
        if(!body.reason.trim())return error(422,'VALIDATION_FAILED','Review reason required')
        this.#flags.set(name,body.enabled);return staged({key:name,enabled:body.enabled},fixtureId(name==='demo_video_preview'?2910:2911),body.reason.trim())
      }
      case 'adminCreatePricing':case 'adminCreateGpuBudgets':case 'adminCreatePlans':{
        const body=input.body as Schemas['PricingConfigWrite']|Schemas['GpuBudgetsConfigWrite']|Schemas['PlansConfigWrite']
        if(!body.reason.trim())return error(422,'VALIDATION_FAILED','Draft reason required')
        const row={id:this.#id(),status:'DRAFT' as const,effective_at:null,published_at:null}
        if(operation==='adminCreatePricing'){
          const definition=(body as Schemas['PricingConfigWrite']).definition
          if(definition.minimum_credit_units>definition.base_credit_units)return error(422,'VALIDATION_FAILED','Minimum exceeds base')
          const item={...row,version:d.pricing.length+1,definition};d.pricing.push(item);return staged(item,item.id,body.reason.trim())
        }
        if(operation==='adminCreateGpuBudgets'){
          const definition=(body as Schemas['GpuBudgetsConfigWrite']).definition
          if(definition.provisioning_enabled||definition.max_workers!==0||definition.hourly_minor!==0||definition.daily_minor!==0||definition.monthly_minor!==0)return error(422,'VALIDATION_FAILED','Preview budget must remain zero and provisioning disabled')
          const item={...row,version:d.budgets.length+1,definition};d.budgets.push(item);return staged(item,item.id,body.reason.trim())
        }
        const definition=(body as Schemas['PlansConfigWrite']).definition
        const item={...row,version:d.plans.length+1,definition};d.plans.push(item);return staged(item,item.id,body.reason.trim())
      }
      default:return error(403,'FORBIDDEN','Unsupported synthetic admin operation')
    }
  }
}
export function createAdminPreview(persona:Persona='COMBINED',now?:()=>number){
  const transport=new AdminPreviewTransport(persona,now),api=new ApiClient(transport,()=>session.csrfToken())
  const session:SessionController=new SessionController(api)
  return {api,session,persona}
}
export type AdminPersona=Persona
