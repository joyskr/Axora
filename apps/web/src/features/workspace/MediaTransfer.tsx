import { useEffect,useRef,useState } from 'react'
import { Link } from 'react-router-dom'
import { failureNotice } from '../../api/client'
import type { Schemas } from '../../api/client'
import { mediaMetadata,mockMediaPolicy,retentionLabel } from '../../api/media-mock'
import { getDemoWorkspace } from '../../api/workspace-session'
import product from '../../../../../design/phase-3/prototype/assets/cobalt-product.webp'
import storyboard from '../../../../../design/phase-3/prototype/assets/night-drive.webp'

const idempotency=()=>({'Idempotency-Key':crypto.randomUUID()})
const bytes=(n:number)=>n.toLocaleString('en-IN')+' B'
const delay=(ms:number)=>new Promise<void>(resolve=>window.setTimeout(resolve,ms))
export function RetentionCountdown({expiresAt}:{expiresAt:string|null}){
  const [now,setNow]=useState(Date.now)
  useEffect(()=>{
    if(!expiresAt)return
    const deadline=Date.parse(expiresAt)
    let timer:number|undefined
    function tick(){
      const current=Date.now(),remaining=deadline-current
      setNow(current)
      if(remaining>0)timer=window.setTimeout(tick,Math.min(remaining,remaining<=60_000?1000:30_000))
    }
    tick()
    return()=>window.clearTimeout(timer)
  },[expiresAt])
  return <small className="media-retention">{expiresAt?retentionLabel(expiresAt,now):'No scheduled expiry · bundled sample'}</small>
}

export function StorageMeter({storage}:{storage:Schemas['StorageUsage']}){
  const total=storage.used_bytes+storage.reserved_bytes,available=Math.max(0,storage.quota_bytes-total)
  return <div className="panel media-storage">
    <h2>Demo storage</h2>
    <div className="storage-summary"><strong>{bytes(available)} available</strong><span>{bytes(storage.quota_bytes)} fixture quota</span></div>
    <progress aria-label="Used and reserved storage" max={Math.max(1,storage.quota_bytes)} value={Math.min(total,storage.quota_bytes)}/>
    <p>{bytes(storage.used_bytes)} used · {bytes(storage.reserved_bytes)} reserved · {bytes(storage.quota_bytes)} quota</p>
    {storage.over_quota&&<p role="alert">Storage quota exceeded. Delete eligible media and wait for cleanup.</p>}
    <p>Promotional output: 24 hours. Eligible paid-credit demo output: 7 days. Saving generated media or favoriting does not extend retention. Uploaded references use separate temporary or saved policies.</p>
  </div>
}
type Metadata=NonNullable<ReturnType<typeof mediaMetadata>>
type Stage='idle'|'starting'|'transferring'|'checking'|'done'|'cancelled'|'error'
export function MediaTransfer({storage,onChange}:{storage:Schemas['StorageUsage']|undefined;onChange:(asset?:Schemas['Media'])=>void}){
  const [metadata,setMetadata]=useState<Metadata|null>(null),[save,setSave]=useState(false),[stage,setStage]=useState<Stage>('idle'),[message,setMessage]=useState(''),[progress,setProgress]=useState(0),[result,setResult]=useState<Schemas['Media']|null>(null)
  const run=useRef<AbortController|null>(null),mounted=useRef(true)
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;run.current?.abort()}},[])
  const busy=['starting','transferring','checking'].includes(stage)
  const available=storage?Math.max(0,storage.quota_bytes-storage.used_bytes-storage.reserved_bytes):0
  function choose(type:string,size:number){
    const selected=mediaMetadata(type,size)
    setMetadata(selected);setResult(null);setProgress(0)
    setStage(selected?'idle':'error');setMessage(selected?'':'Unsupported file metadata. Select PNG, JPEG, WebP, MP4 or WebM, 1–1,000,000 bytes.')
  }
  async function start(){
    if(run.current||!metadata||!storage||metadata.size_bytes>available)return
    const control=new AbortController();run.current=control
    const check=()=>{if(control.signal.aborted)throw Error('cancelled')}
    let grant: Schemas['UploadGrant']|undefined,completed=false
    setStage('starting');setMessage('Requesting synthetic upload authorization…');setProgress(0);setResult(null)
    try{
      const client=await getDemoWorkspace(),{api,org}=client,path={org_id:org}
      check();grant=await api.call('startUpload',{path,headers:idempotency(),body:metadata})
      check();onChange();setStage('transferring');setMessage('Simulating metadata transfer — no file bytes are read.')
      for(const value of [25,50,75,100]){await delay(260);check();setProgress(value)}
      client.simulateUploadTransfer(grant,metadata)
      check();await api.call('completeUpload',{path:{...path,upload_id:grant.upload_id},headers:idempotency(),body:{}})
      completed=true;setStage('checking');setMessage('Quarantined — waiting for synthetic validation status. No actual security scan.')
      let asset:Schemas['Media']|undefined
      for(let n=0;n<20;n++){await delay(300);check();asset=await api.call('getMedia',{path:{...path,asset_id:grant.asset_id}});if(asset.status==='ACTIVE')break}
      if(!asset||asset.status!=='ACTIVE')throw Error('Synthetic validation did not finish')
      if(save){await api.call('saveLibrary',{path:{...path,asset_id:asset.id}});asset=await api.call('getMedia',{path:{...path,asset_id:asset.id}})}
      if(mounted.current){setResult(asset);setStage('done');setMessage(save?'Saved reference preview ready.':'Temporary reference preview ready.');onChange(asset)}
    }catch(error){
      if(mounted.current){setStage(control.signal.aborted?'cancelled':'error');setMessage(control.signal.aborted?'Transfer preview stopped. An abandoned reservation releases after the fixture grant expires and cleanup finishes.':failureNotice(error).message+(completed?' The completed reference may be available in All active media.':''));if(grant)onChange()}
    }finally{run.current=null}
  }
  return <section className="panel media-transfer" aria-labelledby="transfer-heading">
    <h2 id="transfer-heading">Add a reference</h2><p>Simulate upload authorization and validation using sample metadata. Your file contents and file name are not read, retained or sent anywhere.</p>
    <div className="actions"><button className="secondary" disabled={busy} onClick={()=>choose('image/webp',60000)}>Use sample image</button><button className="secondary" disabled={busy} onClick={()=>choose('video/mp4',180000)}>Use sample video</button></div>
    <label className="file-select">Or select metadata from a local file<input type="file" accept="image/png,image/jpeg,image/webp,video/mp4,video/webm" disabled={busy} onChange={e=>{const file=e.target.files?.[0];if(file)choose(file.type,file.size);e.target.value=''}}/></label>
    <small>Fixture limits: PNG, JPEG, WebP, MP4, WebM · up to {bytes(mockMediaPolicy.maxBytes)} per file. Not production file limits.</small>
    {metadata&&<div className="media-transfer-selection"><strong>{metadata.kind==='IMAGE'?'Image':'Video'} metadata</strong><p>{metadata.content_type} · {bytes(metadata.size_bytes)}</p>{!busy&&metadata.size_bytes>available&&storage&&<p role="alert">Not enough demo storage for this reference. Delete eligible media and wait for cleanup.</p>}</div>}
    <label className="transfer-check"><input type="checkbox" checked={save} disabled={busy} onChange={e=>setSave(e.target.checked)}/> Save to library after preview validation</label>
    <p className="studio-muted">Temporary by default: unused references expire after a short demo interval; references used by a job retain at least 24 hours after termination. Saving or adding an uploaded reference to a project applies the illustrative saved-reference policy once. Active references are protected during jobs.</p>
    <div className="actions"><button className="primary" disabled={busy||!metadata||!storage||metadata.size_bytes>available} onClick={()=>void start()}>Start mock upload</button>{busy&&stage!=='checking'&&<button className="secondary" onClick={()=>run.current?.abort()}>Stop transfer preview</button>}</div>
    {busy&&<progress aria-label="Mock transfer progress" max={100} value={progress}/>}
    {message&&<p role={stage==='error'?'alert':'status'} className="public-note">{message}</p>}
    {result&&<div className="actions"><Link className="secondary" to={result.kind==='IMAGE'?'/studio/image?source='+result.id:'/studio/video?workflow=video&source='+result.id}>Use uploaded reference preview</Link></div>}
  </section>
}
export async function downloadIllustration(client:Awaited<ReturnType<typeof getDemoWorkspace>>,asset:Schemas['Media']){
  const grant=await client.api.call('downloadMedia',{path:{org_id:client.org,asset_id:asset.id}})
  // Never navigate to the fictional grant host; download only a known local illustration.
  if(!grant.url.startsWith('https://download.axora.invalid/mock/'+asset.id+'/')||Date.parse(grant.expires_at)<=Date.now())throw Error('Demo download authorization expired')
  const anchor=document.createElement('a')
  anchor.href=asset.kind==='VIDEO'?storyboard:product
  anchor.download=asset.kind==='VIDEO'?'axora-illustrative-storyboard.webp':'axora-illustrative-image.webp'
  document.body.append(anchor);anchor.click();anchor.remove()
}
