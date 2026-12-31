import { describe, expect, it } from 'vitest'
import type { Schemas } from './client'
import { ContractViolation } from './client'
import { createMockApi, demoLogin } from './mock'
import { fixtureId, fixtureOrg } from './fixtures'
import { demoSourceId } from './image-fixtures'
const path={org_id:fixtureOrg.id}
const sample: Schemas['GenerationInput']={generation_type:'TEXT_TO_IMAGE',funding_class:'PROMOTIONAL',selection_mode:'AUTO',prompt:'Demo landscape',output_count:1,aspect_ratio:'1:1',width:768,height:768,parameters:{}}
async function setup(failJobs=false){
  let now=Date.parse('2026-12-31T12:00:00Z')
  const {api,session}=createMockApi({now:()=>now,failJobs})
  await session.login(demoLogin)
  const quote=(input:Partial<Schemas['GenerationInput']>={})=>api.call('quoteGeneration',{path,body:{...sample,...input}})
  const submit=(id:string,key='test-submit-01')=>api.call('submitGeneration',{path,headers:{'Idempotency-Key':key},body:{quote_id:id}})
  const get=(id:string)=>api.call('getGeneration',{path:{...path,job_id:id}})
  const cancel=(id:string,key='test-cancel-01')=>api.call('cancelGeneration',{path:{...path,job_id:id},headers:{'Idempotency-Key':key}})
  const balance=()=>api.call('getCreditBalance',{path})
  return {api,quote,submit,get,cancel,balance,advance:(ms:number)=>{now+=ms}}
}
describe('image studio mock contract',()=>{
  it('validates model capability, parameters, dimensions, source and promotional single output',async()=>{
    const t=await setup()
    const q=await t.quote({parameters:{steps:24,seed:123,guidance:5}})
    expect(q.items).toEqual([{output_no:0,credit_units:500}])
    expect(q.retention_seconds).toBe(86400)
    await expect(t.quote({output_count:2})).rejects.toBeInstanceOf(ContractViolation)
    await expect(t.quote({parameters:{steps:100}})).rejects.toMatchObject({problem:{code:'UNSUPPORTED_PARAMETER'}})
    await expect(t.quote({width:111})).rejects.toMatchObject({problem:{code:'UNSUPPORTED_PARAMETER'}})
    await expect(t.quote({generation_type:'IMAGE_TO_IMAGE'})).rejects.toMatchObject({problem:{code:'VALIDATION_FAILED'}})
    expect((await t.quote({generation_type:'IMAGE_TO_IMAGE',source_asset_id:demoSourceId})).input.source_asset_id).toBe(demoSourceId)
    const {prompt: _unused,...upscale}=sample;void _unused
    const u=await t.api.call('quoteGeneration',{path,body:{...upscale,generation_type:'IMAGE_UPSCALE',source_asset_id:demoSourceId}})
    expect(u.independent_outputs).toBe(false)
    await expect(t.quote({generation_type:'TEXT_TO_VIDEO'})).rejects.toMatchObject({problem:{code:'UNSUPPORTED_PARAMETER'}})
  })
  it('locks quotes, deduplicates submission, reserves class-specific units and blocks concurrent submission',async()=>{
    const t=await setup(), before=await t.balance()
    const q=await t.quote(),j=await t.submit(q.id)
    expect(j.status).toBe('QUEUED')
    expect(await t.submit(q.id)).toEqual(j)
    expect((await t.balance()).promotional_available_units).toBe(before.promotional_available_units-500)
    expect((await t.balance()).paid_available_units).toBe(before.paid_available_units)
    expect((await t.balance()).reserved_units).toBe(500)
    await expect(t.submit(q.id,'second-key-01')).rejects.toMatchObject({problem:{code:'QUOTE_USED'}})
    const q2=await t.quote({funding_class:'PAID'})
    await expect(t.submit(q2.id)).rejects.toMatchObject({problem:{code:'IDEMPOTENCY_CONFLICT'}})
    await expect(t.submit(q2.id,'third-key-01')).rejects.toMatchObject({problem:{code:'CONCURRENCY_LIMIT'}})
  })
  it('progresses monotonic revisions, protects finalization, publishes media and settles only once',async()=>{
    const t=await setup(),q=await t.quote(),j=await t.submit(q.id)
    t.advance(500); const wait=await t.get(j.id)
    expect(wait).toMatchObject({status:'WAITING_FOR_GPU',progress_percent:null,can_cancel:true})
    expect(await t.get(j.id)).toEqual(wait)
    t.advance(3500);const active=await t.get(j.id)
    expect(active.status).toBe('IN_PROGRESS');expect(active.can_cancel).toBe(false)
    await expect(t.cancel(j.id)).rejects.toMatchObject({problem:{code:'JOB_NOT_CANCELLABLE'}})
    t.advance(3200);expect((await t.get(j.id)).status).toBe('FINALIZING')
    expect((await t.api.call('listMedia',{path})).items).toHaveLength(2)
    t.advance(1500);const completed=await t.get(j.id)
    expect(completed).toMatchObject({status:'COMPLETED',charged_credit_units:500,reserved_credit_units:0,can_cancel:false})
    expect(completed.outputs[0]).toMatchObject({status:'SUCCEEDED',charged_units:500})
    const id=completed.outputs[0]!.asset_id!
    expect((await t.api.call('getMedia',{path:{...path,asset_id:id}})).origin).toBe('GENERATED')
    expect((await t.api.call('getStorageUsage',{path})).used_bytes).toBe(60000)
    expect((await t.balance()).reserved_units).toBe(0)
    expect((await t.balance()).promotional_available_units).toBe(500)
    expect(await t.get(j.id)).toEqual(completed)
  })
  it('cancels before inference and restores exact paid allocations',async()=>{
    const t=await setup(),before=await t.balance(),q=await t.quote({funding_class:'PAID',output_count:4,width:1024,height:1024})
    const j=await t.submit(q.id)
    expect((await t.balance()).subscription_available_units).toBe(0)
    expect((await t.balance()).purchased_available_units).toBe(2000)
    const accepted=await t.cancel(j.id);expect(accepted.status).toBe('CANCEL_REQUESTED')
    expect(await t.cancel(j.id)).toEqual(accepted)
    t.advance(1700);expect(await t.get(j.id)).toMatchObject({status:'CANCELLED',charged_credit_units:0})
    expect(await t.balance()).toEqual(before)
  })
  it('uses subscription before purchased credits without mixing promotional units',async()=>{
    const t=await setup(),first=await t.quote({funding_class:'PAID'}),job=await t.submit(first.id,'mixed-paid-01')
    t.advance(9000);await t.get(job.id)
    const second=await t.quote({funding_class:'PAID',output_count:4,width:1024,height:1024})
    const next=await t.submit(second.id,'mixed-paid-02')
    const reserved=await t.balance()
    expect(reserved.subscription_available_units).toBe(0)
    expect(reserved.purchased_available_units).toBe(1500)
    expect(reserved.promotional_available_units).toBe(1000)
    await t.cancel(next.id,'mixed-cancel-02')
    t.advance(1700);await t.get(next.id)
    expect(await t.balance()).toMatchObject({subscription_available_units:2500,purchased_available_units:2000,promotional_available_units:1000,reserved_units:0})
  })
  it('restores credits on simulated system failure and does not publish media',async()=>{
    const t=await setup(true),before=await t.balance(),q=await t.quote(),j=await t.submit(q.id)
    t.advance(9000);expect(await t.get(j.id)).toMatchObject({status:'FAILED',charged_credit_units:0,error_code:'INTERNAL_ERROR'})
    expect(await t.balance()).toEqual(before)
    expect((await t.api.call('listMedia',{path})).items).toHaveLength(2)
  })
  it('rejects expired and insufficient quotes, foreign org, unknown media',async()=>{
    const t=await setup(),q=await t.quote()
    t.advance(61000);await expect(t.submit(q.id)).rejects.toMatchObject({problem:{code:'QUOTE_EXPIRED'}})
    const paid=await t.quote({funding_class:'PAID',output_count:4,width:1024,height:1024})
    const j=await t.submit(paid.id,'paid-submit-01')
    t.advance(9000);await t.get(j.id)
    const q2=await t.quote({funding_class:'PAID',output_count:4,width:1024,height:1024})
    await expect(t.submit(q2.id,'paid-submit-02')).rejects.toMatchObject({problem:{code:'INSUFFICIENT_CREDITS'}})
    await expect(t.api.call('getGeneration',{path:{org_id:fixtureId(99),job_id:j.id}})).rejects.toMatchObject({status:403})
    await expect(t.api.call('getMedia',{path:{...path,asset_id:fixtureId(999)}})).rejects.toMatchObject({status:404})
  })
})
