import { describe,expect,it } from 'vitest'
import { createMockApi,demoLogin } from './mock'
import { fixtureId,fixtureOrg } from './fixtures'
import { demoSourceId } from './image-fixtures'
import { mediaMetadata,mockMediaPolicy,retentionLabel } from './media-mock'
import type { Schemas } from './client'
const path={org_id:fixtureOrg.id}
const metadata={content_type:'image/webp',size_bytes:60000,kind:'IMAGE'} as const
const key=(key:string)=>({'Idempotency-Key':key})
const input:Schemas['GenerationInput']={generation_type:'IMAGE_TO_IMAGE',funding_class:'PROMOTIONAL',selection_mode:'AUTO',prompt:'Demo',output_count:1,aspect_ratio:'1:1',width:768,height:768,parameters:{},source_asset_id:demoSourceId}
async function setup(){
  let time=Date.parse('2026-12-31T12:00:00Z')
  const client=createMockApi({now:()=>time});await client.session.login(demoLogin)
  const advance=async(ms:number)=>{time+=ms;if(ms>=14*60_000){await client.session.logout();await client.session.login(demoLogin)}}
  const start=(body:Schemas['UploadInit']=metadata,id='upload-init-001')=>client.api.call('startUpload',{path,body,headers:key(id)})
  const complete=(grant:Schemas['UploadGrant'],body:Schemas['UploadComplete']={},id='upload-done-001')=>client.api.call('completeUpload',{path:{...path,upload_id:grant.upload_id},body,headers:key(id)})
  async function uploaded(body:Schemas['UploadInit']=metadata){const grant=await start(body);client.simulateUploadTransfer(grant,body);await complete(grant,body.checksum?{checksum:body.checksum}:{});await advance(mockMediaPolicy.quarantineMs);return grant.asset_id}
  return {...client,start,complete,uploaded,advance,now:()=>time}
}
describe('media transfer/lifecycle fixture',()=>{
  it('validates MIME, kind, size and scopes before reserving; exact replay and conflicting keys',async()=>{
    const t=await setup()
    expect(mediaMetadata('image/png',100)).toEqual({kind:'IMAGE',size_bytes:100,content_type:'image/png'})
    expect(mediaMetadata('application/pdf',1)).toBeNull()
    expect(mediaMetadata('__proto__',1)).toBeNull()
    expect(mediaMetadata('image/png',0)).toBeNull()
    await expect(t.start({...metadata,kind:'VIDEO'})).rejects.toMatchObject({status:422})
    await expect(t.start({...metadata,size_bytes:1000001})).rejects.toMatchObject({status:422})
    await expect(t.api.call('startUpload',{path:{org_id:fixtureId(999)},body:metadata,headers:key('cross-org')})).rejects.toMatchObject({status:403})
    const grant=await t.start()
    expect(await t.start()).toEqual(grant)
    await expect(t.start({...metadata,size_bytes:60001})).rejects.toMatchObject({problem:{code:'IDEMPOTENCY_CONFLICT'}})
    expect(await t.api.call('getStorageUsage',{path})).toMatchObject({used_bytes:0,reserved_bytes:60000})
    expect((await t.api.call('listMedia',{path})).items.map(a=>a.id)).not.toContain(grant.asset_id)
    await expect(t.start({...metadata,size_bytes:950000},'too-big-001')).rejects.toMatchObject({problem:{code:'STORAGE_QUOTA_EXCEEDED'}})
  })
  it('requires exact simulated transfer and checksum, quarantines before activation and restricts download',async()=>{
    const t=await setup(),body={...metadata,checksum:'synthetic-checksum'}
    const grant=await t.start(body),ap={...path,asset_id:grant.asset_id}
    await expect(t.complete(grant,{checksum:body.checksum})).rejects.toMatchObject({status:409})
    expect(()=>t.simulateUploadTransfer({...grant,put_url:'https://example.invalid/'},body)).toThrow()
    expect(()=>t.simulateUploadTransfer(grant,{...body,size_bytes:1})).toThrow()
    t.simulateUploadTransfer(grant,body)
    await expect(t.complete(grant,{checksum:'wrong'})).rejects.toMatchObject({status:422})
    const completed=await t.complete(grant,{checksum:body.checksum})
    expect(completed.status).toBe('QUARANTINED')
    expect(await t.complete(grant,{checksum:body.checksum})).toEqual(completed)
    expect(await t.api.call('getStorageUsage',{path})).toMatchObject({used_bytes:60000,reserved_bytes:0})
    await expect(t.api.call('downloadMedia',{path:ap})).rejects.toMatchObject({status:404})
    await expect(t.api.call('favoriteMedia',{path:ap})).rejects.toMatchObject({status:404})
    await t.advance(mockMediaPolicy.quarantineMs)
    const a=await t.api.call('getMedia',{path:ap})
    expect(a).toMatchObject({status:'ACTIVE',saved:false})
    expect(Date.parse(a.expires_at!)-t.now()).toBe(mockMediaPolicy.unusedMs)
    const dl=await t.api.call('downloadMedia',{path:ap})
    expect(dl.url).toContain('https://download.axora.invalid/mock/'+grant.asset_id)
    expect(Date.parse(dl.expires_at)-t.now()).toBe(mockMediaPolicy.downloadMs)
    await t.session.logout()
    expect(()=>t.simulateUploadTransfer(grant,body)).toThrow()
  })
  it('holds abandoned reservation until grant expiry plus cleanup; expired grant cannot complete or transfer',async()=>{
    const t=await setup(),grant=await t.start()
    await t.advance(mockMediaPolicy.grantMs)
    expect(()=>t.simulateUploadTransfer(grant,metadata)).toThrow()
    await expect(t.complete(grant)).rejects.toMatchObject({status:409})
    expect((await t.api.call('getStorageUsage',{path})).reserved_bytes).toBe(60000)
    await t.advance(mockMediaPolicy.cleanupMs)
    expect((await t.api.call('getStorageUsage',{path})).reserved_bytes).toBe(0)
    await expect(t.api.call('getMedia',{path:{...path,asset_id:grant.asset_id}})).rejects.toMatchObject({status:404})
  })
  it('automatically expires unused uploads and holds bytes until async cleanup; preserves short download expiry',async()=>{
    const t=await setup(),id=await t.uploaded(),ap={...path,asset_id:id}
    await t.advance(mockMediaPolicy.unusedMs-500)
    const dl=await t.api.call('downloadMedia',{path:ap})
    expect(Date.parse(dl.expires_at)-t.now()).toBe(500)
    await t.advance(500)
    await expect(t.api.call('downloadMedia',{path:ap})).rejects.toMatchObject({status:404})
    expect((await t.api.call('getStorageUsage',{path})).used_bytes).toBe(60000)
    await t.advance(mockMediaPolicy.cleanupMs)
    expect((await t.api.call('getStorageUsage',{path})).used_bytes).toBe(0)
  })
  it('protects active references, sets 24h post-terminal temporary retention, preserves history/credits after deletion',async()=>{
    const t=await setup(),id=await t.uploaded(),ap={...path,asset_id:id}
    await t.advance(mockMediaPolicy.unusedMs-1000)
    const q=await t.api.call('quoteGeneration',{path,body:{...input,source_asset_id:id}})
    const j=await t.api.call('submitGeneration',{path,body:{quote_id:q.id},headers:key('media-job')})
    await expect(t.api.call('deleteMedia',{path:ap,headers:key('protected-delete')})).rejects.toMatchObject({problem:{code:'STATE_CONFLICT'}})
    await t.advance(2000)
    expect((await t.api.call('getStorageUsage',{path})).used_bytes).toBe(60000)
    await t.advance(7000)
    const job=await t.api.call('getGeneration',{path:{...path,job_id:j.id}})
    expect(job.status).toBe('COMPLETED')
    expect(Date.parse((await t.api.call('getMedia',{path:ap})).expires_at!)-t.now()).toBe(mockMediaPolicy.temporaryMs)
    const output=job.outputs[0]!.asset_id!,op={...path,asset_id:output},balance=await t.api.call('getCreditBalance',{path})
    const req={path:op,headers:key('delete-output')}
    expect(await t.api.call('deleteMedia',req)).toMatchObject({id:output,status:'DELETION_REQUESTED'})
    expect(await t.api.call('deleteMedia',req)).toMatchObject({id:output,status:'DELETION_REQUESTED'})
    await expect(t.api.call('downloadMedia',{path:op})).rejects.toMatchObject({status:404})
    expect((await t.api.call('getStorageUsage',{path})).used_bytes).toBe(120000)
    await t.advance(mockMediaPolicy.deleteStageMs)
    expect((await t.api.call('getMedia',{path:op})).status).toBe('DELETING')
    await t.advance(mockMediaPolicy.cleanupMs)
    expect((await t.api.call('getStorageUsage',{path})).used_bytes).toBe(60000)
    expect((await t.api.call('getGeneration',{path:{...path,job_id:j.id}})).charged_credit_units).toBe(job.charged_credit_units)
    expect(await t.api.call('getCreditBalance',{path})).toEqual(balance)
  })
  it('captures saved reference retention once, removes associations during cleanup and prevents double storage',async()=>{
    const t=await setup(),id=await t.uploaded(),ap={...path,asset_id:id}
    await t.api.call('saveLibrary',{path:ap})
    const expiry=(await t.api.call('getMedia',{path:ap})).expires_at!
    expect(Date.parse(expiry)-t.now()).toBe(mockMediaPolicy.savedMs)
    await t.advance(1000);await t.api.call('unsaveLibrary',{path:ap});await t.api.call('saveLibrary',{path:ap})
    const p=await t.api.call('createProject',{path,headers:key('media-project'),body:{name:'Reference project'}}),pp={...path,project_id:p.id}
    await t.api.call('linkProjectAsset',{path:pp,headers:key('media-link'),body:{asset_id:id}})
    await t.api.call('favoriteMedia',{path:ap})
    expect((await t.api.call('getMedia',{path:ap})).expires_at).toBe(expiry)
    expect((await t.api.call('getStorageUsage',{path})).used_bytes).toBe(60000)
    await t.api.call('deleteMedia',{path:ap,headers:key('delete-reference')})
    expect((await t.api.call('listLibrary',{path})).items).toHaveLength(0)
    expect((await t.api.call('listFavorites',{path})).items).toHaveLength(0)
    expect((await t.api.call('listProjectAssets',{path:pp})).items).toHaveLength(0)
    await t.advance(mockMediaPolicy.cleanupMs)
    expect((await t.api.call('getStorageUsage',{path})).used_bytes).toBe(0)
    expect((await t.api.call('getProject',{path:pp})).id).toBe(p.id)
  })
  it('enforces shared quota for generation and initial sample save/link, with pending uploads included',async()=>{
    const t=await setup()
    await t.start({...metadata,size_bytes:990000})
    await expect(t.api.call('saveLibrary',{path:{...path,asset_id:demoSourceId}})).rejects.toMatchObject({problem:{code:'STORAGE_QUOTA_EXCEEDED'}})
    const p=await t.api.call('createProject',{path,headers:key('quota-project'),body:{name:'Quota'}})
    await expect(t.api.call('linkProjectAsset',{path:{...path,project_id:p.id},headers:key('quota-link'),body:{asset_id:demoSourceId}})).rejects.toMatchObject({problem:{code:'STORAGE_QUOTA_EXCEEDED'}})
    const q=await t.api.call('quoteGeneration',{path,body:input})
    await expect(t.api.call('submitGeneration',{path,body:{quote_id:q.id},headers:key('quota-job')})).rejects.toMatchObject({problem:{code:'STORAGE_QUOTA_EXCEEDED'}})
    expect(retentionLabel(new Date(t.now()-1).toISOString(),t.now())).toContain('Expired')
  })
})
