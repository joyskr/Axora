import {describe,it,expect} from 'vitest'
import {createMockApi,demoLogin} from './mock'
import {fixtureId,fixtureOrg} from './fixtures'
import type {Schemas} from './client'
import {CreditMock} from './credit-mock'
const path={org_id:fixtureOrg.id}
const key=(s:string)=>({'Idempotency-Key':s})
async function setup(){
  let now=Date.parse('2026-12-31T12:00:00Z')
  const {api,session}=createMockApi({now:()=>now});await session.login(demoLogin)
  return {api,session,advance:(ms:number)=>{now+=ms}}
}
const image: Schemas['GenerationInput']={generation_type:'TEXT_TO_IMAGE',funding_class:'PAID',selection_mode:'AUTO',prompt:'Synthetic demo',output_count:1,aspect_ratio:'1:1',width:768,height:768,parameters:{}}
describe('billing mock contract',()=>{
  it('shows coherent allocations and job-linked immutable reservation/settlement movements',async()=>{
    const {api,advance}=await setup(),before=await api.call('getCreditBalance',{path})
    const q=await api.call('quoteGeneration',{path,body:image}),j=await api.call('submitGeneration',{path,headers:key('billing-test-submit'),body:{quote_id:q.id}})
    const reserved=(await api.call('listAllocations',{path})).items
    expect(reserved.find(a=>a.kind==='SUBSCRIPTION')).toMatchObject({available_units:2500,reserved_units:500})
    expect(reserved.find(a=>a.kind==='PURCHASED')?.available_units).toBe(before.purchased_available_units)
    advance(9000);await api.call('getGeneration',{path:{...path,job_id:j.id}})
    const history=(await api.call('listCreditHistory',{path})).items.filter(h=>h.job_id===j.id)
    expect(history.map(h=>h.kind)).toEqual(['SETTLE','RESERVE'])
    expect(history.every(h=>h.units===500)).toBe(true)
    expect(await api.call('getCreditBalance',{path})).toMatchObject({paid_available_units:4500,reserved_units:0,promotional_available_units:1000})
    expect((await api.call('listCreditHistory',{path})).items.filter(h=>h.job_id===j.id)).toEqual(history)
  })
  it('protects reservations at expiry, restores failed expired funding for seven days and lapses voluntary cancellation',()=>{
    let now=Date.parse('2026-12-31T12:00:00Z'),id=1000
    const ledger=new CreditMock(()=>now,()=>fixtureId(id++)),job=fixtureId(999)
    const units=ledger.reserve('PROMOTIONAL',500,job)!
    now+=86400001
    expect(ledger.balance()).toMatchObject({promotional_available_units:0,reserved_units:500})
    ledger.settle(units,job,'FAILED')
    expect(ledger.allocations().find(a=>a.kind==='COMPENSATION')).toMatchObject({funding_class:'PROMOTIONAL',available_units:500,expires_at:new Date(now+7*86400000).toISOString()})
    expect(ledger.balance()).toMatchObject({promotional_available_units:500,paid_available_units:5000,reserved_units:0})
    const again=ledger.reserve('PROMOTIONAL',500,job)!
    now+=7*86400000+1;ledger.settle(again,job,'CANCELLED')
    expect(ledger.balance()).toMatchObject({promotional_available_units:0,reserved_units:0,purchased_available_units:2000})
  })
  it('creates idempotent pending pack/custom orders and no fulfillment, invoices or credit grants',async()=>{
    const {api,advance}=await setup(),before=await api.call('getCreditBalance',{path})
    const pack=(await api.call('listCreditPacks',{path})).items[0]!
    const request={path,headers:key('billing-pack-order'),body:{kind:'CREDIT_PACK' as const,pack_version_id:pack.version_id}}
    const order=await api.call('createPurchaseOrder',request)
    expect(order).toMatchObject({status:'PENDING',amount_minor:pack.amount_minor,currency:pack.currency})
    expect(await api.call('createPurchaseOrder',request)).toEqual(order)
    await expect(api.call('createPurchaseOrder',{...request,body:{kind:'CUSTOM_CREDITS',credit_units:2000}})).rejects.toMatchObject({problem:{code:'IDEMPOTENCY_CONFLICT'}})
    const checkout={path:{...path,order_id:order.id},headers:key('billing-start-checkout')}
    const attempt=await api.call('startCheckout',checkout)
    expect(attempt).toMatchObject({provider:'MOCK',checkout_url:null})
    expect(await api.call('startCheckout',checkout)).toEqual(attempt)
    expect((await api.call('listPayments',{path})).items).toHaveLength(1)
    expect((await api.call('listInvoices',{path})).items).toEqual([])
    expect(await api.call('getCreditBalance',{path})).toEqual(before)
    await expect(api.call('createPurchaseOrder',{path,headers:key('billing-custom-bad'),body:{kind:'CUSTOM_CREDITS',credit_units:1}})).rejects.toMatchObject({problem:{code:'VALIDATION_FAILED'}})
    expect(await api.call('createPurchaseOrder',{path,headers:key('billing-custom-good'),body:{kind:'CUSTOM_CREDITS',credit_units:2000}})).toMatchObject({status:'PENDING',amount_minor:20000})
    advance(600001);expect(await api.call('getPurchaseOrder',{path:checkout.path})).toMatchObject({status:'EXPIRED'})
    expect((await api.call('listPayments',{path})).items[0]?.status).toBe('EXPIRED')
  })
  it('prorates an illustrative same-frequency upgrade and blocks activation without verified payment',async()=>{
    const {api,advance}=await setup(),before=await api.call('getSubscription',{path}),balance=await api.call('getCreditBalance',{path})
    const target=(await api.call('listPlans',{path})).items[2]!
    advance(300000)
    const q=await api.call('quoteSubscriptionChange',{path,body:{target_plan_version_id:target.version_id,target_price_id:target.prices[0]!.id,type:'UPGRADE'}})
    expect(q.amount_minor).toBe(Math.ceil(20000*(30*86400000-300000)/(30*86400000)))
    expect(q.extra_credit_units).toBe(Math.floor(3000*(30*86400000-300000)/(30*86400000)))
    await expect(api.call('confirmSubscriptionChange',{path,headers:key('billing-upgrade-confirm'),body:{quote_id:q.id}})).rejects.toMatchObject({problem:{code:'PAYMENT_UNVERIFIED'}})
    expect(await api.call('createPurchaseOrder',{path,headers:key('billing-upgrade-order'),body:{kind:'UPGRADE',change_quote_id:q.id}})).toMatchObject({status:'PENDING',amount_minor:q.amount_minor})
    expect(await api.call('getSubscription',{path})).toEqual(before)
    expect(await api.call('getCreditBalance',{path})).toEqual(balance)
  })
  it('blocks lower quota including reservations, but renewal cancellation never checks storage',async()=>{
    const {api}=await setup(),before=await api.call('getSubscription',{path})
    const q=await api.call('quoteGeneration',{path,body:image});await api.call('submitGeneration',{path,headers:key('billing-storage-job'),body:{quote_id:q.id}})
    const target=(await api.call('listPlans',{path})).items[0]!
    const change=await api.call('quoteSubscriptionChange',{path,body:{target_plan_version_id:target.version_id,target_price_id:target.prices[0]!.id,type:'DOWNGRADE'}})
    expect(change).toMatchObject({storage_eligible:false,reserved_bytes:60000,excess_bytes:10000})
    await expect(api.call('confirmSubscriptionChange',{path,headers:key('billing-downgrade'),body:{quote_id:change.id}})).rejects.toMatchObject({problem:{code:'DOWNGRADE_STORAGE_BLOCKED'}})
    expect(await api.call('cancelSubscription',{path,headers:key('billing-cancel')})).toEqual({...before,auto_renew:false})
    expect((await api.call('getCreditBalance',{path})).purchased_available_units).toBe(2000)
  })
  it('schedules eligible interval transitions without changing current period or credits; quote expiry and scope enforced',async()=>{
    const {api,advance}=await setup(),before=await api.call('getSubscription',{path})
    const current=(await api.call('listPlans',{path})).items[1]!,body={target_plan_version_id:current.version_id,target_price_id:current.prices[1]!.id,type:'INTERVAL_CHANGE' as const}
    const expired=await api.call('quoteSubscriptionChange',{path,body})
    advance(61000)
    await expect(api.call('confirmSubscriptionChange',{path,headers:key('billing-expired-change'),body:{quote_id:expired.id}})).rejects.toMatchObject({problem:{code:'QUOTE_EXPIRED'}})
    const q=await api.call('quoteSubscriptionChange',{path,body})
    expect(q).toMatchObject({effective_at:before.period_end,extra_credit_units:0,amount_minor:0})
    const request={path,headers:key('billing-interval-change'),body:{quote_id:q.id}}
    expect(await api.call('confirmSubscriptionChange',request)).toMatchObject({status:'SCHEDULED'})
    expect(await api.call('confirmSubscriptionChange',request)).toMatchObject({status:'SCHEDULED'})
    expect(await api.call('getSubscription',{path})).toEqual(before)
    await expect(api.call('getSubscription',{path:{org_id:fixtureId(999)}})).rejects.toMatchObject({status:403})
  })
  it('updates synthetic profile, preferences and gives deletion impact without deleting anything',async()=>{
    const {api}=await setup()
    expect(await api.call('updateAccount',{body:{display_name:'Demo Creative'}})).toMatchObject({display_name:'Demo Creative'})
    expect(await api.call('getAccount')).toMatchObject({display_name:'Demo Creative',status:'ACTIVE'})
    expect(await api.call('setPreferences',{body:{theme:'LIGHT',locale:'en-US'}})).toMatchObject({theme:'LIGHT',locale:'en-US'})
    expect((await api.call('listSessions')).items).toHaveLength(1)
    expect(await api.call('previewDeletion')).toMatchObject({active_subscription:true,active_jobs:0,media_bytes:0})
    expect((await api.call('getAccount')).status).toBe('ACTIVE')
  })
})
