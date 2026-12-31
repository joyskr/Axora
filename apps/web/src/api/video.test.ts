import { describe, expect, it } from 'vitest'
import type { Schemas } from './client'
import { ContractViolation } from './client'
import { createMockApi, demoLogin } from './mock'
import { fixtureOrg } from './fixtures'
import { demoSourceId } from './image-fixtures'
import { videoSourceId } from './video-fixtures'
const path={org_id:fixtureOrg.id}
const sample:Schemas['GenerationInput']={generation_type:'TEXT_TO_VIDEO',funding_class:'PROMOTIONAL',selection_mode:'AUTO',prompt:'A slow cinematic pan',output_count:1,aspect_ratio:'16:9',width:854,height:480,duration_ms:3000,parameters:{}}
async function setup(failJobs=false){
  let now=Date.parse('2026-12-31T12:00:00Z')
  const {api,session}=createMockApi({now:()=>now,failJobs})
  await session.login(demoLogin)
  return {api,quote:(input:Partial<Schemas['GenerationInput']>={})=>api.call('quoteGeneration',{path,body:{...sample,...input}}),
    submit:(id:string,key='video-submit-01')=>api.call('submitGeneration',{path,headers:{'Idempotency-Key':key},body:{quote_id:id}}),
    get:(id:string)=>api.call('getGeneration',{path:{...path,job_id:id}}),
    cancel:(id:string)=>api.call('cancelGeneration',{path:{...path,job_id:id},headers:{'Idempotency-Key':'video-cancel-01'}}),
    balance:()=>api.call('getCreditBalance',{path}),advance:(ms:number)=>{now+=ms}}
}
describe('video studio mock contract',()=>{
  it('quotes preview and direct full quality independently by resolution and duration',async()=>{
    const t=await setup(),low=await t.quote(),high=await t.quote({funding_class:'PAID',width:1280,height:720}),long=await t.quote({funding_class:'PAID',width:1280,height:720,duration_ms:5000})
    expect([low.max_credit_units,high.max_credit_units,long.max_credit_units]).toEqual([500,1500,1700])
    expect(low.workflow_id).not.toBe(high.workflow_id)
    expect(low.retention_seconds).toBe(86400)
    expect(low.input.duration_ms).toBe(3000)
  })
  it('validates source types, frame controls, camera, duration and single output',async()=>{
    const t=await setup()
    await expect(t.quote({generation_type:'IMAGE_TO_VIDEO'})).rejects.toMatchObject({problem:{code:'VALIDATION_FAILED'}})
    await expect(t.quote({generation_type:'IMAGE_TO_VIDEO',source_asset_id:videoSourceId})).rejects.toMatchObject({problem:{code:'VALIDATION_FAILED'}})
    await expect(t.quote({generation_type:'VIDEO_TO_VIDEO',source_asset_id:demoSourceId})).rejects.toMatchObject({problem:{code:'VALIDATION_FAILED'}})
    const i=await t.quote({generation_type:'IMAGE_TO_VIDEO',source_asset_id:demoSourceId,first_frame_asset_id:demoSourceId,last_frame_asset_id:demoSourceId,parameters:{camera_movement:'dolly_in'}})
    expect(i.input).toMatchObject({source_asset_id:demoSourceId,first_frame_asset_id:demoSourceId,last_frame_asset_id:demoSourceId,parameters:{camera_movement:'dolly_in'}})
    expect((await t.quote({generation_type:'VIDEO_TO_VIDEO',source_asset_id:videoSourceId})).input.source_asset_id).toBe(videoSourceId)
    await expect(t.quote({first_frame_asset_id:demoSourceId})).rejects.toMatchObject({problem:{code:'UNSUPPORTED_PARAMETER'}})
    await expect(t.quote({parameters:{camera_movement:'invalid'}})).rejects.toMatchObject({problem:{code:'UNSUPPORTED_PARAMETER'}})
    await expect(t.quote({duration_ms:12000})).rejects.toMatchObject({problem:{code:'UNSUPPORTED_PARAMETER'}})
    await expect(t.quote({funding_class:'PAID',output_count:2})).rejects.toMatchObject({problem:{code:'BULK_NOT_ALLOWED'}})
    await expect(t.quote({generation_type:'VIDEO_UPSCALE' as Schemas['GenerationType']})).rejects.toBeInstanceOf(ContractViolation)
  })
  it('expires quotes, protects finalization and settles a VIDEO asset exactly once',async()=>{
    const t=await setup(),expired=await t.quote()
    t.advance(61000);await expect(t.submit(expired.id)).rejects.toMatchObject({problem:{code:'QUOTE_EXPIRED'}})
    const q=await t.quote(),j=await t.submit(q.id)
    t.advance(7200);expect((await t.get(j.id)).status).toBe('FINALIZING')
    await expect(t.cancel(j.id)).rejects.toMatchObject({problem:{code:'JOB_NOT_CANCELLABLE'}})
    t.advance(1800);const done=await t.get(j.id)
    expect(done).toMatchObject({status:'COMPLETED',charged_credit_units:500})
    expect(await t.api.call('getMedia',{path:{...path,asset_id:done.outputs[0]!.asset_id!}})).toMatchObject({kind:'VIDEO',origin:'GENERATED'})
    expect(await t.balance()).toMatchObject({promotional_available_units:500,reserved_units:0})
    expect(await t.get(j.id)).toEqual(done)
  })
  it('releases the selected funding class on cancellation and failure',async()=>{
    const t=await setup(),before=await t.balance(),q=await t.quote({funding_class:'PAID',width:1280,height:720}),j=await t.submit(q.id)
    expect((await t.balance()).promotional_available_units).toBe(before.promotional_available_units)
    await t.cancel(j.id);t.advance(1700);expect((await t.get(j.id)).status).toBe('CANCELLED')
    expect(await t.balance()).toEqual(before)
    const failed=await setup(true),initial=await failed.balance(),fq=await failed.quote(),fj=await failed.submit(fq.id)
    failed.advance(9000);expect((await failed.get(fj.id)).status).toBe('FAILED')
    expect(await failed.balance()).toEqual(initial)
  })
})
