import {describe,it,expect} from 'vitest'
import {adminPreviewLogin,adminPreviewMfa,adminReadOperations,createAdminPreview} from './admin-mock'
import type {AdminPersona} from './admin-mock'
import {adminPermissions,adminRoles} from './admin-permissions'
import {createMockApi,demoLogin} from './mock'
import {fixtureId} from './fixtures'
const key=(s:string)=>({'Idempotency-Key':s})
async function setup(persona:AdminPersona='COMBINED'){
  const preview=createAdminPreview(persona,()=>Date.parse('2026-12-31T12:00:00Z'))
  expect((await preview.session.login(adminPreviewLogin)).status).toBe('mfa-required')
  expect((await preview.session.verifyMfa(adminPreviewMfa)).status).toBe('authenticated')
  return preview
}
describe('isolated admin preview',()=>{
  it('requires synthetic MFA; ordinary session cannot access admin reads; super admin has no bypass',async()=>{
    const {api,session}=createAdminPreview('SUPER_ADMIN')
    await session.login(adminPreviewLogin)
    await expect(api.call('adminAudit',{query:{}})).rejects.toMatchObject({status:401})
    await expect(session.verifyMfa('123456')).rejects.toMatchObject({status:401})
    await session.verifyMfa(adminPreviewMfa)
    expect((await api.call('adminAudit',{query:{}})).items).toHaveLength(0)
    await expect(api.call('adminJobs',{query:{}})).rejects.toMatchObject({status:403})
    const customer=createMockApi();await customer.session.login(demoLogin)
    await expect(customer.api.call('adminUsers',{query:{}})).rejects.toMatchObject({status:403})
    await expect(api.call('getAccount')).rejects.toMatchObject({status:403})
  })
  it('validates all 21 read fixtures against frozen contract and paginates lists',async()=>{
    const {api}=await setup()
    for(const op of adminReadOperations){
      if(op==='adminAnalytics'){expect((await api.call(op)).metrics.verified_revenue_minor).toBe(0);continue}
      const data=await api.call(op,{query:{limit:1}})
      expect(Array.isArray(data.items),op).toBe(true)
    }
    const jobs=await api.call('adminJobs',{query:{limit:1}})
    expect(jobs.items).toHaveLength(1)
    expect((await api.call('adminJobs',{query:{cursor:jobs.next_cursor!,limit:1}})).items[0]?.id).not.toBe(jobs.items[0]?.id)
    await expect(api.call('adminJobs',{query:{cursor:'bad'}})).rejects.toMatchObject({status:400})
  })
  it('enforces frozen role mapping for each read operation',async()=>{
    expect(Object.keys(adminPermissions)).toHaveLength(52)
    for(const role of adminRoles){
      const {api}=await setup(role)
      for(const op of adminReadOperations){
        const request=op==='adminAnalytics'?api.call(op):api.call(op,{query:{}})
        if(adminPermissions[op]===role)await expect(request).resolves.toBeDefined()
        else await expect(request).rejects.toMatchObject({status:403})
      }
    }
  })
  it('stages cancellation only for eligible fixture jobs, deduplicates and audits without wallet effects',async()=>{
    const {api}=await setup(),jobs=(await api.call('adminJobs',{query:{}})).items
    const final=jobs.find(j=>j.status==='FINALIZING')!,queued=jobs.find(j=>j.status==='QUEUED')!
    await expect(api.call('adminCancelJob',{path:{job_id:final.id},headers:key('final-cancel-01'),body:{reason:'Synthetic check'}})).rejects.toMatchObject({problem:{code:'JOB_NOT_CANCELLABLE'}})
    const request={path:{job_id:queued.id},headers:key('queued-cancel-01'),body:{reason:'Synthetic review'}}
    const result=await api.call('adminCancelJob',request)
    expect(result).toMatchObject({status:'CANCEL_REQUESTED',can_cancel:false,reserved_credit_units:500})
    expect(await api.call('adminCancelJob',request)).toEqual(result)
    await expect(api.call('adminCancelJob',{...request,body:{reason:'Changed'}})).rejects.toMatchObject({problem:{code:'IDEMPOTENCY_CONFLICT'}})
    expect((await api.call('adminAudit',{query:{}})).items).toMatchObject([{action:'PREVIEW_adminCancelJob',target_id:queued.id,reason:'Synthetic review'}])
    const customer=createMockApi();await customer.session.login(demoLogin)
    expect((await customer.api.call('listGenerations',{path:{org_id:fixtureId(2)}})).items).toEqual([])
    expect((await customer.api.call('getCreditBalance',{path:{org_id:fixtureId(2)}})).paid_available_units).toBe(5000)
  })
  it('stages case and appeal decisions with reason and audit, rejects invalid state/decision',async()=>{
    const {api}=await setup(),c=(await api.call('adminModerationCases',{query:{}})).items[0]!,a=(await api.call('adminAppeals',{query:{}})).items[0]!
    await expect(api.call('adminReviewCase',{path:{case_id:c.id},headers:key('case-wrong-01'),body:{decision:'UPHOLD',reason:'Wrong decision'}})).rejects.toMatchObject({status:422})
    expect(await api.call('adminReviewCase',{path:{case_id:c.id},headers:key('case-block-01'),body:{decision:'BLOCK',reason:'Synthetic reason'}})).toMatchObject({status:'RESOLVED',outcome:'BLOCK'})
    await expect(api.call('adminReviewCase',{path:{case_id:c.id},headers:key('case-again-01'),body:{decision:'ALLOW',reason:'Second review'}})).rejects.toMatchObject({status:409})
    expect(await api.call('adminReviewAppeal',{path:{appeal_id:a.id},headers:key('appeal-review-01'),body:{decision:'OVERTURN',reason:'Synthetic appeal'}})).toMatchObject({status:'OVERTURNED'})
    expect((await api.call('adminAudit',{query:{}})).items).toHaveLength(2)
  })
  it('creates draft versions only, refuses publication/provisioning, and restricts demo feature flags',async()=>{
    const {api}=await setup()
    const price=(await api.call('adminListPricing',{query:{}})).items[0]!
    const newPrice=await api.call('adminCreatePricing',{headers:key('price-draft-01'),body:{reason:'Fixture quote test',definition:{...price.definition,base_credit_units:600}}})
    expect(newPrice).toMatchObject({version:2,status:'DRAFT',published_at:null})
    await expect(api.call('adminPublishPricing',{path:{version_id:newPrice.id},headers:key('price-publish-01'),body:{reason:'Forbidden publish',effective_at:'2027-01-01T00:00:00Z'}})).rejects.toMatchObject({status:403})
    const plan=(await api.call('adminListPlans',{query:{}})).items[0]!
    expect(await api.call('adminCreatePlans',{headers:key('plan-draft-01'),body:{reason:'Fixture plan',definition:{...plan.definition,allocation_units:3500}}})).toMatchObject({version:2,status:'DRAFT'})
    const budget=(await api.call('adminListGpuBudgets',{query:{}})).items[0]!
    await expect(api.call('adminCreateGpuBudgets',{headers:key('budget-unsafe-01'),body:{reason:'Fixture unsafe',definition:{...budget.definition,provisioning_enabled:true}}})).rejects.toMatchObject({status:422})
    expect(await api.call('adminCreateGpuBudgets',{headers:key('budget-safe-01'),body:{reason:'Fixture zero',definition:budget.definition}})).toMatchObject({status:'DRAFT',definition:{max_workers:0,provisioning_enabled:false}})
    await expect(api.call('adminFeatureFlag',{path:{key:'live_payment'},headers:key('flag-unknown-01'),body:{enabled:true,reason:'Fixture'}})).rejects.toMatchObject({status:404})
    expect(await api.call('adminFeatureFlag',{path:{key:'demo_video_preview'},headers:key('flag-demo-01'),body:{enabled:false,reason:'Fixture'}})).toMatchObject({enabled:false})
    expect((await api.call('adminAudit',{query:{}})).items).toHaveLength(4)
  })
})
