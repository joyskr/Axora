import {describe,it,expect} from 'vitest'
import {createMockApi,demoLogin} from './mock'
import type {Schemas} from './client'
import {fixtureOrg,fixtureId} from './fixtures'
import {demoSourceId} from './image-fixtures'
import {clearDemoWorkspace,getDemoWorkspace} from './workspace-session'
const path={org_id:fixtureOrg.id}
const input:Schemas['GenerationInput']={generation_type:'TEXT_TO_IMAGE',funding_class:'PROMOTIONAL',selection_mode:'AUTO',prompt:'Demo',output_count:1,aspect_ratio:'1:1',width:768,height:768,parameters:{}}
async function setup(){
  let now=Date.parse('2026-12-31T12:00:00Z')
  const {api,session}=createMockApi({now:()=>now});await session.login(demoLogin)
  return {api,session,advance:(ms:number)=>{now+=ms}}
}
describe('shared workspace contract',()=>{
  it('deduplicates projects/links, rejects cross-org, renames, unlinks and deletes without deleting media',async()=>{
    const {api}=await setup()
    const request={path,headers:{'Idempotency-Key':'project-create-01'},body:{name:'Campaign'}}
    const project=await api.call('createProject',request)
    expect(await api.call('createProject',request)).toEqual(project)
    await expect(api.call('createProject',{...request,body:{name:'Other'}})).rejects.toMatchObject({problem:{code:'IDEMPOTENCY_CONFLICT'}})
    const pp={...path,project_id:project.id}
    expect(await api.call('renameProject',{path:pp,body:{name:'Renamed'}})).toMatchObject({name:'Renamed'})
    await expect(api.call('getProject',{path:{...pp,org_id:fixtureId(999)}})).rejects.toMatchObject({status:403})
    const link={path:pp,headers:{'Idempotency-Key':'project-link-01'},body:{asset_id:demoSourceId}}
    await api.call('linkProjectAsset',link);await api.call('linkProjectAsset',link)
    expect((await api.call('listProjectAssets',{path:pp})).items).toHaveLength(1)
    await api.call('unlinkProjectAsset',{path:{...pp,asset_id:demoSourceId}})
    expect((await api.call('listProjectAssets',{path:pp})).items).toHaveLength(0)
    await api.call('deleteProject',{path:pp})
    expect((await api.call('getMedia',{path:{...path,asset_id:demoSourceId}})).id).toBe(demoSourceId)
  })
  it('automatically publishes output to library and project, preserves expiry and history',async()=>{
    const {api,session,advance}=await setup()
    const p=await api.call('createProject',{path,headers:{'Idempotency-Key':'project-create-02'},body:{name:'Demo footage'}})
    const pp={...path,project_id:p.id}
    const q=await api.call('quoteGeneration',{path,body:{...input,project_id:p.id}})
    const j=await api.call('submitGeneration',{path,headers:{'Idempotency-Key':'project-submit-02'},body:{quote_id:q.id}})
    await expect(api.call('deleteProject',{path:pp})).rejects.toMatchObject({problem:{code:'STATE_CONFLICT'}})
    advance(9000)
    const completed=await api.call('getGeneration',{path:{...path,job_id:j.id}}),id=completed.outputs[0]!.asset_id!,ap={...path,asset_id:id}
    const asset=await api.call('getMedia',{path:ap})
    expect(asset.saved).toBe(true)
    expect((await api.call('listLibrary',{path})).items.map(a=>a.id)).toContain(id)
    expect((await api.call('listProjectAssets',{path:pp})).items.map(a=>a.id)).toContain(id)
    await api.call('favoriteMedia',{path:ap})
    expect((await api.call('listFavorites',{path})).items[0]).toMatchObject({id,expires_at:asset.expires_at})
    await api.call('unsaveLibrary',{path:ap})
    expect((await api.call('listLibrary',{path})).items).toHaveLength(0)
    await api.call('saveLibrary',{path:ap})
    await api.call('deleteProject',{path:pp})
    expect((await api.call('getMedia',{path:ap})).expires_at).toBe(asset.expires_at)
    advance(86400001)
    await session.logout();await session.login(demoLogin)
    await expect(api.call('getMedia',{path:ap})).rejects.toMatchObject({status:404})
    expect((await api.call('listFavorites',{path})).items).toHaveLength(0)
    expect((await api.call('listLibrary',{path})).items).toHaveLength(0)
    expect((await api.call('listGenerations',{path})).items[0]?.id).toBe(j.id)
  })
  it('rejects deleted project at submit and supports preset CRUD',async()=>{
    const {api}=await setup()
    const p=await api.call('createProject',{path,headers:{'Idempotency-Key':'project-create-03'},body:{name:'Temporary'}})
    const q=await api.call('quoteGeneration',{path,body:{...input,project_id:p.id}})
    await api.call('deleteProject',{path:{...path,project_id:p.id}})
    await expect(api.call('submitGeneration',{path,headers:{'Idempotency-Key':'project-submit-03'},body:{quote_id:q.id}})).rejects.toMatchObject({problem:{code:'STATE_CONFLICT'}})
    const preset=await api.call('createPreset',{path,body:{name:'Studio',settings:{prompt:'Blue product'}}})
    const pp={...path,preset_id:preset.id}
    expect(await api.call('updatePreset',{path:pp,body:{name:'Studio 2',settings:{prompt:'New'}}})).toMatchObject({name:'Studio 2'})
    await api.call('deletePreset',{path:pp})
    expect((await api.call('listPresets',{path})).items).toHaveLength(0)
  })
  it('shares client across routes and clears only the in-memory demo',async()=>{
    await clearDemoWorkspace()
    const a=await getDemoWorkspace(),b=await getDemoWorkspace()
    expect(a.api).toBe(b.api)
    await a.api.call('createProject',{path,headers:{'Idempotency-Key':'project-create-04'},body:{name:'Shared'}})
    expect((await b.api.call('listProjects',{path})).items).toHaveLength(1)
    await clearDemoWorkspace()
    expect((await (await getDemoWorkspace()).api.call('listProjects',{path})).items).toHaveLength(0)
    await clearDemoWorkspace()
  })
})
