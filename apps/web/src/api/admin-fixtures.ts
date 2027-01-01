import type { Schemas } from './client'
import { fixtureId,fixtureModels } from './fixtures'
const id=(n:number)=>fixtureId(2000+n)
const at=(now:number,days=0)=>new Date(now+days*86400000).toISOString()
const version=(n:number)=>({id:id(n),version:1,status:'DRAFT' as const,effective_at:null,published_at:null})
export function adminFixtures(now:number){
  const jobs:Schemas['Job'][]=[
    {id:id(1),quote_id:id(101),status:'QUEUED',stage:null,progress_percent:null,reserved_credit_units:500,charged_credit_units:null,can_cancel:true,outputs:[{output_no:0,status:'PENDING',asset_id:null,charged_units:0}],revision:1,accepted_at:at(now),terminal_at:null,error_code:null},
    {id:id(2),quote_id:id(102),status:'FINALIZING',stage:'MODERATING',progress_percent:null,reserved_credit_units:1500,charged_credit_units:null,can_cancel:false,outputs:[{output_no:0,status:'PENDING',asset_id:null,charged_units:0}],revision:5,accepted_at:at(now),terminal_at:null,error_code:null},
    {id:id(3),quote_id:id(103),status:'COMPLETED',stage:null,progress_percent:100,reserved_credit_units:0,charged_credit_units:500,can_cancel:false,outputs:[{output_no:0,status:'SUCCEEDED',asset_id:id(104),charged_units:500}],revision:6,accepted_at:at(now,-1),terminal_at:at(now,-1),error_code:null},
    {id:id(4),quote_id:id(105),status:'FAILED',stage:null,progress_percent:null,reserved_credit_units:0,charged_credit_units:0,can_cancel:false,outputs:[{output_no:0,status:'FAILED',asset_id:null,charged_units:0}],revision:6,accepted_at:at(now,-1),terminal_at:at(now,-1),error_code:'INTERNAL_ERROR'}
  ]
  const workers:Schemas['Worker'][]=[{id:id(10),provider_id:id(11),status:'IDLE',available:true,last_seen_at:at(now),capabilities:{kind:'MOCK',gpu:'Synthetic worker',vram_bytes:0}},{id:id(12),provider_id:id(11),status:'OFFLINE',available:false,last_seen_at:null,capabilities:{kind:'MOCK'}}]
  const users:Schemas['AdminUser'][]=[{id:id(13),email_redacted:'d***@example.invalid',status:'ACTIVE',created_at:at(now,-10)},{id:id(14),email_redacted:'r***@example.invalid',status:'RESTRICTED',created_at:at(now,-8)}]
  const models:Schemas['ModelsConfigVersion'][]=fixtureModels.map((m,i)=>({...version(20+i),definition:{model_id:m.id,name:m.name,version:m.version,capabilities:m.capabilities,adapter:'mock',workflow_ref:'fixture-only',artifact_refs:[],license_status:'PENDING',license_source:'urn:axora:fixture:license-pending',minimum_vram_bytes:1,minimum_ram_bytes:1}}))
  const pricing:Schemas['PricingConfigVersion'][]=[{...version(30),definition:{model_version_id:fixtureModels[0]!.version_id,base_credit_units:500,minimum_credit_units:500,parameter_factors:[]}}]
  const packs:Schemas['CreditPacksConfigVersion'][]=[{...version(31),definition:{pack_id:id(32),units:1000,amount_minor:10000,currency:'INR',region:'IN'}}]
  const promotions:Schemas['PromotionsConfigVersion'][]=[{...version(33),definition:{code:'DEMO_ONLY',grant_units:1000,max_grants_per_verified_user:1,max_grants_per_org:1,daily_budget_units:1000,monthly_budget_units:1000,validity_seconds:86400,eligible_model_versions:[fixtureModels[0]!.version_id],compatible_campaign_ids:[],requires_verified_email:true}}]
  const plans:Schemas['PlansConfigVersion'][]=[{...version(34),definition:{plan_id:id(35),name:'Demo Starter draft',allocation_units:3000,allocation_frequency:'MONTHLY',entitlements:{model_version_ids:fixtureModels.map(m=>m.version_id),generator_types:['TEXT_TO_IMAGE','TEXT_TO_VIDEO'],max_concurrent_jobs:1,max_paid_outputs:4,storage_quota_bytes:1000000,media_retention_seconds:604800,queue_weight:1,max_resolution_pixels:1048576,max_video_duration_ms:8000},prices:[{region:'IN',currency:'INR',interval:'MONTHLY',amount_minor:20000,tax_inclusive:false}]}}]
  const budgets:Schemas['GpuBudgetsConfigVersion'][]=[{...version(36),definition:{scope:'DEMO',currency:'INR',hourly_minor:0,daily_minor:0,monthly_minor:0,max_workers:0,provisioning_enabled:false}}]
  const providers:Schemas['GpuProvidersConfigVersion'][]=[{...version(11),definition:{code:'mock-only',kind:'MOCK',enabled:true,regions:['IN']}}]
  const retention:Schemas['RetentionConfigVersion'][]=[{...version(37),definition:{code:'PROMOTIONAL_DEMO',retention_seconds:86400,quota_bytes:1000000,downgrade_grace_seconds:0,abandoned_upload_seconds:3600}}]
  const taxes:Schemas['TaxRulesConfigVersion'][]=[{...version(38),definition:{jurisdiction:'Demo — not configured',rules:[]}}]
  const policies:Schemas['ModerationPoliciesConfigVersion'][]=[{...version(39),definition:{policy_version:1,policy_ref:'synthetic-review-only',enabled:true}}]
  const cases:Schemas['Case'][]=[{id:id(40),status:'OPEN',outcome:null,review_deadline:at(now,1)},{id:id(41),status:'RESOLVED',outcome:'ALLOW',review_deadline:at(now,-1)}]
  const appeals:Schemas['Appeal'][]=[{id:id(42),action_id:id(43),status:'OPEN',created_at:at(now)}]
  const deletions:Schemas['Deletion'][]=[{id:id(44),status:'DEACTIVATED',deactivated_at:at(now,-5),recovery_deadline:at(now,25)},{id:id(45),status:'IRREVERSIBLE_CLEANUP',deactivated_at:at(now,-31),recovery_deadline:at(now,-1)}]
  const reconciliation:Schemas['Reconciliation'][]=[{id:id(46),payment_id:null,status:'OPEN',reason:'Synthetic unmatched event; no payment captured'}]
  const audit:Schemas['AuditEntry'][]=[]
  return {jobs,workers,users,models,pricing,packs,promotions,plans,budgets,providers,retention,taxes,policies,cases,appeals,deletions,reconciliation,audit}
}
