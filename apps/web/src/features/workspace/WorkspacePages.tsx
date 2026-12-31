import { useEffect,useRef,useState } from 'react'
import { Link,useNavigate,useParams } from 'react-router-dom'
import { ApiError,failureNotice } from '../../api/client'
import type { Schemas } from '../../api/client'
import { getDemoWorkspace } from '../../api/workspace-session'
import { MediaTransfer,RetentionCountdown,StorageMeter,downloadIllustration } from './MediaTransfer'
import { terminalJob } from '../../api/generation-mock'
import image from '../../../../../design/phase-3/prototype/assets/cobalt-product.webp'
import video from '../../../../../design/phase-3/prototype/assets/night-drive.webp'

type Data={projects:Schemas['Project'][];media:Schemas['Media'][];library:Schemas['Media'][];favorites:Schemas['Media'][];jobs:Schemas['Job'][];presets:Schemas['Preset'][];storage:Schemas['StorageUsage'];project?:Schemas['Project'];projectAssets:Schemas['Media'][]}
type Client=Awaited<ReturnType<typeof getDemoWorkspace>>
const query={limit:100}
async function read(client:Client,projectId?:string):Promise<Data>{
  const {api,org}=client,path={org_id:org}
  const [projects,media,library,favorites,jobs,presets,storage]=await Promise.all([
    api.call('listProjects',{path,query}),api.call('listMedia',{path,query}),api.call('listLibrary',{path,query}),api.call('listFavorites',{path,query}),api.call('listGenerations',{path,query}),api.call('listPresets',{path,query}),api.call('getStorageUsage',{path})])
  const project=projectId?await api.call('getProject',{path:{...path,project_id:projectId}}):undefined
  const projectAssets=projectId?(await api.call('listProjectAssets',{path:{...path,project_id:projectId},query})).items:[]
  return {projects:projects.items,media:media.items,library:library.items,favorites:favorites.items,jobs:jobs.items,presets:presets.items,storage,project,projectAssets}
}
function useWorkspace(projectId?:string,refreshMedia=false){
  const [data,setData]=useState<Data|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[revision,setRevision]=useState(0)
  const [cleanup,setCleanup]=useState<{id:string;status:string}|null>(null),mutation=useRef(false)
  useEffect(()=>{
    let live=true
    setError('')
    getDemoWorkspace().then(c=>read(c,projectId)).then(d=>{if(live)setData(d)}).catch(e=>{if(live)setError(failureNotice(e).message)})
    return()=>{live=false}
  },[projectId,revision])
  async function mutate(work:(client:Client)=>Promise<unknown>){
    if(mutation.current)return false
    mutation.current=true;setBusy(true);setError('')
    try {const c=await getDemoWorkspace();await work(c);setData(await read(c,projectId));return true}
    catch(e){setError(e instanceof ApiError&&e.problem.code==='STATE_CONFLICT'&&e.problem.message==='Demo media is used by an active job.'?'This reference is protected by an active job. Wait for it to finish before deleting.':failureNotice(e).message);return false}
    finally{mutation.current=false;setBusy(false)}
  }
  async function deleteAsset(id:string){
    return mutate(async c=>{
      try{const accepted=await c.api.call('deleteMedia',{path:{org_id:c.org,asset_id:id},headers:key()});setCleanup({id,status:accepted.status})}
      catch(e){if(e instanceof ApiError&&e.problem.code==='STATE_CONFLICT')throw new ApiError(e.status,{...e.problem,message:'Demo media is used by an active job.'});throw e}
    })
  }
  const cleanupId=cleanup?.status!=='DELETED'?cleanup?.id:undefined
  useEffect(()=>{
    if(!cleanupId)return
    let live=true,timer:number|undefined
    async function poll(){
      try{const c=await getDemoWorkspace(),a=await c.api.call('getMedia',{path:{org_id:c.org,asset_id:cleanupId!}})
        if(live){setCleanup({id:cleanupId!,status:a.status});timer=window.setTimeout(()=>void poll(),500)}
      }catch(e){if(live){if(e instanceof ApiError&&e.status===404){setCleanup({id:cleanupId!,status:'DELETED'});setRevision(v=>v+1)}else setError(failureNotice(e).message)}}
    }
    timer=window.setTimeout(()=>void poll(),500)
    return()=>{live=false;window.clearTimeout(timer)}
  },[cleanupId])
  // Reconcile recently expired assets and abandoned grants while the library is open.
  useEffect(()=>{if(!refreshMedia)return;const timer=window.setInterval(()=>{if(!mutation.current)setRevision(v=>v+1)},15000);return()=>window.clearInterval(timer)},[refreshMedia])
  return {data,error,busy,mutate,deleteAsset,cleanup,refresh:()=>setRevision(v=>v+1)}
}
type Workspace=ReturnType<typeof useWorkspace>
function Status({state}:{state:Workspace}){
  return <>{state.cleanup&&<p role="status" className="public-note">{state.cleanup.status==='DELETED'?'Demo cleanup complete. Storage refreshed; generation history remains.':'Deletion requested · '+state.cleanup.status.replaceAll('_',' ').toLowerCase()+'. Storage is released after cleanup.'}</p>}{state.error&&<p className="studio-error" role="alert">{state.error} <button className="secondary" onClick={state.refresh}>Retry</button></p>}{!state.data&&!state.error&&<p role="status">Loading demo workspace…</p>}</>
}
function Heading({title,children}:{title:string;children:string}){return <div className="page-heading"><h1>{title}</h1><p>{children}</p></div>}
const key=()=>({'Idempotency-Key':crypto.randomUUID()})
const date=(v:string)=>new Date(v).toLocaleString('en-IN')
function MediaCard({asset,state,projectId}:{asset:Schemas['Media'];state:Workspace;projectId?:string}){
  const [project,setProject]=useState(''),[confirm,setConfirm]=useState(false),[downloadStatus,setDownloadStatus]=useState(''),[downloading,setDownloading]=useState(false)
  const id=asset.id
  const source=encodeURIComponent(id)
  return <article className="panel media-card">
    <img loading="lazy" decoding="async" src={asset.kind==='VIDEO'?video:image} alt={asset.kind==='VIDEO'?'Illustrative video storyboard':'Illustrative image sample'}/>
    <h3>{asset.kind==='VIDEO'?'Video':'Image'} · {asset.origin==='GENERATED'?'Demo output':asset.expires_at?'Uploaded reference preview':'Sample source'}</h3>
    <p className="media-id">{id}</p>
    <p>{asset.size_bytes.toLocaleString('en-IN')} B · {asset.expires_at?'Expires '+date(asset.expires_at):'Sample (no expiry)'}</p><RetentionCountdown expiresAt={asset.expires_at}/>
    <div className="media-actions">
      <button className="secondary" disabled={state.busy} aria-pressed={asset.favorite} onClick={()=>void state.mutate(({api,org})=>api.call(asset.favorite?'unfavoriteMedia':'favoriteMedia',{path:{org_id:org,asset_id:id}}))}>{asset.favorite?'Remove favorite':'Favorite'}</button>
      <button className="secondary" disabled={state.busy} aria-pressed={asset.saved} onClick={()=>void state.mutate(({api,org})=>api.call(asset.saved?'unsaveLibrary':'saveLibrary',{path:{org_id:org,asset_id:id}}))}>{asset.saved?'Remove from library':'Save to library'}</button>
      {asset.kind==='IMAGE'?<><Link className="secondary" to={'/studio/image?source='+source}>Image variation</Link><Link className="secondary" to={'/studio/video?source='+source}>Image to video</Link><Link className="secondary" to={'/upscale?source='+source}>Upscale image</Link></>:<><Link className="secondary" to={'/studio/video?source='+source+'&workflow=video'}>Video variation</Link><Link className="secondary" to={'/studio/video?source='+source+'&workflow=upscale'}>Review video upscale</Link></>}
    </div>
    {projectId?<button className="secondary" disabled={state.busy} onClick={()=>void state.mutate(({api,org})=>api.call('unlinkProjectAsset',{path:{org_id:org,project_id:projectId,asset_id:id}}))}>Remove from project</button>:<div className="media-assignment"><label>Add to project<select value={project} onChange={e=>setProject(e.target.value)}><option value="">Select project</option>{state.data?.projects.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label><button className="secondary" disabled={!project||state.busy} onClick={()=>void state.mutate(({api,org})=>api.call('linkProjectAsset',{path:{org_id:org,project_id:project},headers:key(),body:{asset_id:id}}))}>Add</button></div>}
    <div className="media-actions">
      <button className="secondary" disabled={downloading||state.busy} onClick={async()=>{setDownloading(true);setDownloadStatus('');try{await downloadIllustration(await getDemoWorkspace(),asset);setDownloadStatus('Illustration download requested. No original or generated file exists in this preview.')}catch(e){setDownloadStatus(failureNotice(e).message)}finally{setDownloading(false)}}}>{asset.kind==='VIDEO'?'Download sample storyboard':'Download sample image'}</button>
      {!confirm&&<button className="secondary" disabled={state.busy||!!(state.cleanup&&state.cleanup.status!=='DELETED')} onClick={()=>setConfirm(true)}>Delete media</button>}
    </div>
    {downloadStatus&&<p role="status">{downloadStatus}</p>}
    {confirm&&<div className="media-delete-confirm"><h4>Delete this demo asset?</h4><p>Removes it from the library, favorites and projects after cleanup. History and settled credits remain. Active job dependencies block deletion.</p><div className="actions"><button className="secondary" onClick={()=>setConfirm(false)}>Keep media</button><button className="primary" disabled={state.busy||!!(state.cleanup&&state.cleanup.status!=='DELETED')} onClick={()=>void state.deleteAsset(id).then(ok=>{if(ok)setConfirm(false)})}>Confirm delete media</button></div></div>}
    <small>Illustrative preview only. Downloads contain a bundled sample, never uploaded bytes or actual generated output.</small>
  </article>
}
export function Projects(){
  const state=useWorkspace(),[name,setName]=useState('')
  return <section className="foundation-page"><Heading title="Projects">Optional creative projects organize media without duplicating it. Demo data lasts until reload or clear.</Heading><Status state={state}/>
    <form className="panel workspace-form" onSubmit={e=>{e.preventDefault();void state.mutate(async({api,org})=>{await api.call('createProject',{path:{org_id:org},headers:key(),body:{name:name.trim()}});setName('')})}}>
      <label>Project name<input required maxLength={160} value={name} onChange={e=>setName(e.target.value)} placeholder="Campaign or creative idea"/></label><button className="primary" disabled={!name.trim()||state.busy||!state.data}>Create project</button>
    </form>
    <div className="workspace-cards">{state.data?.projects.map(p=><Link className="panel quick-link" key={p.id} to={'/project/'+p.id}><div><h3>{p.name}</h3><small>Created {date(p.created_at)}</small></div><span aria-hidden="true">→</span></Link>)}</div>
    {state.data?.projects.length===0&&<p>No projects yet. Generate directly in a studio or create a project.</p>}
  </section>
}
export function ProjectDetail(){
  const {projectId}=useParams(),state=useWorkspace(projectId,true),[name,setName]=useState(''),[confirm,setConfirm]=useState(false),[assign,setAssign]=useState(''),navigate=useNavigate()
  const p=state.data?.project
  return <section className="foundation-page"><Heading title="Project detail">Project associations do not copy or delete media.</Heading><Link to="/projects">← All projects</Link><Status state={state}/>{p&&<>
    <div className="panel"><h2>{p.name}</h2><div className="actions"><Link className="primary" to={'/studio/image?project='+p.id}>Create image in project</Link><Link className="secondary" to={'/studio/video?project='+p.id}>Create video in project</Link></div>
      <form className="workspace-form" onSubmit={e=>{e.preventDefault();void state.mutate(async({api,org})=>{await api.call('renameProject',{path:{org_id:org,project_id:p.id},body:{name:name.trim()}});setName('')})}}><label>Rename project<input value={name} onChange={e=>setName(e.target.value)} required maxLength={160}/></label><button className="secondary" disabled={!name.trim()||state.busy}>Rename</button></form>
      <div className="workspace-form"><label>Assign existing media<select value={assign} onChange={e=>setAssign(e.target.value)}><option value="">Choose media</option>{state.data?.media.filter(m=>!state.data?.projectAssets.some(a=>a.id===m.id)).map(m=><option key={m.id} value={m.id}>{m.kind} · {m.id.slice(-8)}</option>)}</select></label><button className="secondary" disabled={!assign||state.busy} onClick={()=>void state.mutate(async({api,org})=>{await api.call('linkProjectAsset',{path:{org_id:org,project_id:p.id},headers:key(),body:{asset_id:assign}});setAssign('')})}>Assign media</button></div>
      {!confirm?<button className="secondary" onClick={()=>setConfirm(true)}>Delete project</button>:<div><p>Delete this demo project only? Library media stays available.</p><div className="actions"><button className="secondary" onClick={()=>setConfirm(false)}>Keep project</button><button className="primary" disabled={state.busy} onClick={()=>void state.mutate(async({api,org})=>{await api.call('deleteProject',{path:{org_id:org,project_id:p.id}});navigate('/projects')})}>Confirm delete project</button></div></div>}
    </div><h2>Project media</h2><div className="workspace-cards">{state.data?.projectAssets.map(a=><MediaCard key={a.id} asset={a} state={state} projectId={p.id}/>)}</div>{!state.data?.projectAssets.length&&<p>No associated media yet.</p>}
  </>}</section>
}
export function Library({favorites=false}:{favorites?:boolean}){
  const state=useWorkspace(undefined,true),[kind,setKind]=useState('ALL'),[search,setSearch]=useState(''),[scope,setScope]=useState('SAVED')
  const assets=(favorites?state.data?.favorites:scope==='ALL'?state.data?.media:state.data?.library)??[]
  const selected=assets.filter(a=>(kind==='ALL'||a.kind===kind)&&[a.id,a.kind,a.origin].some(v=>v.toLowerCase().includes(search.trim().toLowerCase())))
  return <section className="foundation-page"><Heading title={favorites?'Favorites':'Media library'}>Private demo workspace. Generated outputs appear automatically; uploaded references have temporary or saved lifecycles.</Heading><Status state={state}/>
    {state.data&&<StorageMeter storage={state.data.storage}/>}
    {!favorites&&<MediaTransfer storage={state.data?.storage} onChange={asset=>{if(asset)setScope(asset.saved?'SAVED':'ALL');state.refresh()}}/>}
    {state.data&&<>
    <div className="panel workspace-form"><label>Search media<input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Type, origin or asset ID"/></label><label>Media type<select value={kind} onChange={e=>setKind(e.target.value)}><option value="ALL">All media</option><option value="IMAGE">Images</option><option value="VIDEO">Videos</option></select></label>{!favorites&&<label>Collection<select value={scope} onChange={e=>setScope(e.target.value)}><option value="SAVED">Saved library</option><option value="ALL">All active media</option></select></label>}<button className="secondary" onClick={state.refresh}>Refresh</button></div>
    <div className="workspace-cards">{selected.map(a=><MediaCard key={a.id} asset={a} state={state}/>)}</div>{!selected.length&&<p>No matching media. {favorites?'Favorite an asset in the library.':'Generate a demo output or select All active media.'}</p>}</>}
  </section>
}
export function History(){
  const state=useWorkspace(undefined,true),[status,setStatus]=useState('ALL')
  return <section className="foundation-page"><Heading title="History">Demo jobs remain in history even when their output is no longer available.</Heading><Status state={state}/><div className="panel workspace-form"><label>Job status<select value={status} onChange={e=>setStatus(e.target.value)}><option value="ALL">All jobs</option><option value="COMPLETED">Completed</option><option value="FAILED">Failed</option><option value="CANCELLED">Cancelled</option><option value="ACTIVE">Active</option></select></label><button className="secondary" onClick={state.refresh}>Refresh status</button></div>
    {state.data?.jobs.filter(j=>status==='ALL'||(status==='ACTIVE'?!terminalJob(j):j.status===status)).map(j=><article key={j.id} className="panel history-card"><h3>{j.status.replaceAll('_',' ')}</h3><p>{date(j.accepted_at)} · {j.progress_percent===null?'Progress unavailable':j.progress_percent+'%'} · {j.charged_credit_units===null?'Awaiting settlement':j.charged_credit_units/1000+' demo credits charged'}</p><p className="media-id">{j.id}</p>{j.can_cancel&&<button className="secondary" disabled={state.busy} onClick={()=>void state.mutate(({api,org})=>api.call('cancelGeneration',{path:{org_id:org,job_id:j.id},headers:key()}))}>Cancel demo job</button>}<div className="media-actions">{j.outputs.map(o=>o.asset_id&&state.data?.media.some(a=>a.id===o.asset_id)?<Link key={o.output_no} to="/library">Output {o.output_no+1} in library</Link>:<span key={o.output_no}>Output {o.output_no+1}: {o.asset_id?'Unavailable':o.status}</span>)}</div></article>)}{state.data?.jobs.length===0&&<p>No demo jobs yet.</p>}</section>
}
export function Presets(){
  const state=useWorkspace(),[name,setName]=useState(''),[prompt,setPrompt]=useState(''),[edit,setEdit]=useState('')
  return <section className="foundation-page"><Heading title="Prompt presets">Save and reuse prompt text within the shared demo session. No real prompts are uploaded.</Heading><Status state={state}/><form className="panel workspace-form preset-form" onSubmit={e=>{e.preventDefault();void state.mutate(async({api,org})=>{const body={name:name.trim(),settings:{prompt:prompt.trim()}};if(edit)await api.call('updatePreset',{path:{org_id:org,preset_id:edit},body});else await api.call('createPreset',{path:{org_id:org},body});setName('');setPrompt('');setEdit('')})}}><label>Preset name<input value={name} onChange={e=>setName(e.target.value)} maxLength={160} required/></label><label>Preset prompt<textarea value={prompt} onChange={e=>setPrompt(e.target.value)} maxLength={20000} required/></label><button className="primary" disabled={!name.trim()||!prompt.trim()||state.busy||!state.data}>{edit?'Update preset':'Save preset'}</button>{edit&&<button type="button" className="secondary" onClick={()=>{setEdit('');setName('');setPrompt('')}}>Cancel edit</button>}</form>
    <div className="workspace-cards">{state.data?.presets.map(p=><article className="panel media-card" key={p.id}><h3>{p.name}</h3><p>{typeof p.settings.prompt==='string'?p.settings.prompt:'No prompt'}</p><div className="media-actions"><Link className="secondary" to={'/studio/image?preset='+p.id}>Use in image studio</Link><Link className="secondary" to={'/studio/video?preset='+p.id}>Use in video studio</Link><button className="secondary" onClick={()=>{setEdit(p.id);setName(p.name);setPrompt(typeof p.settings.prompt==='string'?p.settings.prompt:'')}}>Edit preset</button><button className="secondary" disabled={state.busy} onClick={()=>void state.mutate(({api,org})=>api.call('deletePreset',{path:{org_id:org,preset_id:p.id}}))}>Delete preset</button></div></article>)}</div>
  </section>
}
