import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link,useSearchParams } from 'react-router-dom'
import { getDemoWorkspace } from '../../api/workspace-session'
import { failureNotice } from '../../api/client'
import type { FailureNotice, Schemas } from '../../api/client'
import { terminalJob } from '../../api/generation-mock'
import { imageSizes } from '../../api/image-fixtures'
import { isVideoType, videoSizes, videoDurations } from '../../api/video-fixtures'
import drive from '../../../../../design/phase-3/prototype/assets/night-drive.webp'
import hero from '../../../../../design/phase-3/prototype/assets/blue-horizon.webp'
import product from '../../../../../design/phase-3/prototype/assets/cobalt-product.webp'
import alpine from '../../../../../design/phase-3/prototype/assets/alpine-gallery.webp'

const imageTypes = ['TEXT_TO_IMAGE','IMAGE_TO_IMAGE','IMAGE_UPSCALE'] as const
const videoTypes = ['TEXT_TO_VIDEO','IMAGE_TO_VIDEO','VIDEO_TO_VIDEO'] as const
type StudioType = typeof imageTypes[number] | typeof videoTypes[number]
type VideoTier = 'preview' | 'full' | 'upscale'
const labels: Record<StudioType,string> = {TEXT_TO_IMAGE:'Text to image',IMAGE_TO_IMAGE:'Image to image',IMAGE_UPSCALE:'Image upscale',TEXT_TO_VIDEO:'Text to video',IMAGE_TO_VIDEO:'Image to video',VIDEO_TO_VIDEO:'Video to video'}
const credits = (n: number) => new Intl.NumberFormat('en-IN',{ maximumFractionDigits:3 }).format(n/1000)
const statusLabel = (s: string) => s.toLowerCase().replaceAll('_',' ').replace(/^./,x=>x.toUpperCase())
type Context = { client: Awaited<ReturnType<typeof getDemoWorkspace>>; org: string; models: Schemas['Model'][]; media: Schemas['Media'][]; projects: Schemas['Project'][]; balance: Schemas['Balance'] }
type LockedQuote = { value: Schemas['Quote']; fingerprint: string; key: string }
type Parameter = { type: string; minimum?: number; maximum?: number; default?: number | string; enum?: string[] }
const examples = [hero,product,alpine]

export default function ImageStudio({ initialType = 'TEXT_TO_IMAGE' }: { initialType?: StudioType }) {
  const [search]=useSearchParams()
  const [project,setProject]=useState('')
  const initialSearch=useRef(new URLSearchParams(search))
  const video=isVideoType(initialType)
  const types=video?videoTypes:imageTypes
  const [tier,setTier]=useState<VideoTier>('preview')
  const [duration,setDuration]=useState<number>(videoDurations[0])
  const [firstFrame,setFirstFrame]=useState('')
  const [lastFrame,setLastFrame]=useState('')
  const [upscaleSource,setUpscaleSource]=useState('')
  const [upscaleTarget,setUpscaleTarget]=useState('1080p')
  const [submittedInput,setSubmittedInput]=useState<Schemas['GenerationInput']|null>(null)
  const [ctx,setCtx] = useState<Context|null>(null)
  const [mode,setMode] = useState<'simple'|'advanced'>('simple')
  const [type,setType] = useState<StudioType>(initialType)
  const [prompt,setPrompt] = useState('')
  const [negative,setNegative] = useState('')
  const [size,setSize] = useState(0)
  const [funding,setFunding] = useState<Schemas['FundingClass']>('PROMOTIONAL')
  const [count,setCount] = useState(1)
  const [selection,setSelection] = useState('AUTO')
  const [source,setSource] = useState('')
  const [reference,setReference] = useState('')
  const [params,setParams] = useState<Record<string,number|string>>({})
  const [quote,setQuote] = useState<LockedQuote|null>(null)
  const [job,setJob] = useState<Schemas['Job']|null>(null)
  const [busy,setBusy] = useState(false)
  const [notice,setNotice] = useState<FailureNotice|null>(null)
  const [reload,setReload] = useState(0)
  const [pollRetry,setPollRetry] = useState(0)
  const [clock,setClock] = useState(Date.now())
  const action = useRef(false)
  const mounted = useRef(false)
  useEffect(()=>{
    mounted.current=true
    return ()=>{mounted.current=false}
  },[])
  useEffect(()=>{
    let live=true
    async function load(){
      try{
        const client=await getDemoWorkspace(),org=client.org,path={org_id:org}
        const [models,media,balance,projects,presets]=await Promise.all([client.api.call('listModels',{path}),client.api.call('listMedia',{path,query:{limit:100}}),client.api.call('getCreditBalance',{path}),client.api.call('listProjects',{path,query:{limit:100}}),client.api.call('listPresets',{path,query:{limit:100}})])
        if(live){
          setCtx({client,org,models:models.items,media:media.items,projects:projects.items,balance})
          const q=initialSearch.current,asset=media.items.find(a=>a.id===q.get('source')),p=projects.items.find(a=>a.id===q.get('project')),preset=presets.items.find(a=>a.id===q.get('preset'))
          if(p)setProject(p.id)
          if(q.get('project')&&!p)setNotice({kind:'validation',message:'Selected demo project is unavailable. Choose a project or personal library.'})
          if(preset&&typeof preset.settings.prompt==='string')setPrompt(preset.settings.prompt)
          if(asset&&video&&asset.kind==='VIDEO'&&q.get('workflow')==='upscale'){setTier('upscale');setUpscaleSource(asset.id)}
          else if(asset&&video){setType(asset.kind==='VIDEO'?'VIDEO_TO_VIDEO':'IMAGE_TO_VIDEO');setSource(asset.id)}
          else if(asset&&asset.kind==='IMAGE'){setType(initialType==='IMAGE_UPSCALE'?'IMAGE_UPSCALE':'IMAGE_TO_IMAGE');setSource(asset.id)}
          else if(q.get('source')){if(video&&q.get('workflow')==='upscale')setTier('upscale');else setType(video?(q.get('workflow')==='video'?'VIDEO_TO_VIDEO':'IMAGE_TO_VIDEO'):initialType==='IMAGE_UPSCALE'?'IMAGE_UPSCALE':'IMAGE_TO_IMAGE');setNotice({kind:'validation',message:'Selected demo source is unavailable. Choose an active source.'})}
        }
      }catch(e){if(live)setNotice(failureNotice(e))}
    }
    void load()
    return ()=>{live=false}
  },[reload,video,initialType])
  const model=ctx?.models.find(m=>m.available && m.capabilities.some(c=>c.generation_type===type))
  const capability=model?.capabilities.find(c=>c.generation_type===type)
  const maxCount=funding==='PROMOTIONAL'?1:(capability?.max_outputs??1)
  const properties=(capability?.parameter_schema.properties??{}) as Record<string,Parameter>
  const chosen=video?videoSizes[size]!:imageSizes[size]!
  const textOnly=type==='TEXT_TO_IMAGE'||type==='TEXT_TO_VIDEO'
  const gated=video&&tier==='upscale'
  const imageMedia=ctx?.media.filter(m=>m.kind==='IMAGE')??[]
  const videoMedia=ctx?.media.filter(m=>m.kind==='VIDEO')??[]
  const sourceItems=type==='VIDEO_TO_VIDEO'?videoMedia:imageMedia
  const input: Schemas['GenerationInput']={
    ...(project?{project_id:project}:{}),
    generation_type:type,funding_class:funding,selection_mode:mode==='advanced'&&selection==='MANUAL'?'MANUAL':'AUTO',
    ...(mode==='advanced'&&selection==='MANUAL'&&model?{model_version_id:model.version_id}:{}),
    ...(type!=='IMAGE_UPSCALE'?{prompt:prompt.trim()}:{}),
    ...(mode==='advanced'&&negative.trim()&&type!=='IMAGE_UPSCALE'?{negative_prompt:negative.trim()}:{}),
    ...(!textOnly&&source?{source_asset_id:source}:{}),
    ...(video?{duration_ms:duration}:{}),
    ...(type==='IMAGE_TO_VIDEO'&&firstFrame?{first_frame_asset_id:firstFrame}:{}),
    ...(type==='IMAGE_TO_VIDEO'&&lastFrame?{last_frame_asset_id:lastFrame}:{}),
    ...(reference&&type!=='IMAGE_UPSCALE'?{reference_asset_ids:[reference]}:{}),
    output_count:Math.min(count,maxCount),aspect_ratio:chosen.ratio,width:chosen.width,height:chosen.height,
    parameters:mode==='advanced'?Object.fromEntries(Object.entries(params).filter(([key])=>key in properties)):{}
  }
  const fingerprint=JSON.stringify(input)
  const active=job!==null&&!terminalJob(job)
  const locked=quote?.fingerprint===fingerprint&&Date.parse(quote.value.expires_at)>clock?quote:null
  const canQuote=!gated&&!!ctx&&!!capability&&(type==='IMAGE_UPSCALE'||!!prompt.trim())&&(textOnly||!!source)
  useEffect(()=>{
    if(!quote)return
    const timer=window.setInterval(()=>setClock(Date.now()),500)
    return ()=>window.clearInterval(timer)
  },[quote])
  const jobId=job?.id
  useEffect(()=>{
    if(!jobId||!ctx||!active)return
    let live=true
    const {client,org}=ctx
    let timer:number|undefined
    async function poll(){
      try{
        const current=await client.api.call('getGeneration',{path:{org_id:org,job_id:jobId!}})
        const [balance,media]=await Promise.all([client.api.call('getCreditBalance',{path:{org_id:org}}),client.api.call('listMedia',{path:{org_id:org},query:{limit:100}})])
        if(!live)return
        setJob(prev=>prev?.id===current.id&&prev.revision>current.revision?prev:current)
        setCtx(prev=>prev?{...prev,balance,media:media.items}:prev)
        if(!terminalJob(current))timer=window.setTimeout(()=>void poll(),700)
      }catch(error){if(live)setNotice(failureNotice(error))}
    }
    timer=window.setTimeout(()=>void poll(),600)
    return ()=>{live=false;window.clearTimeout(timer)}
    // Only reschedule on the identity of the job/client, never on each refreshed balance.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  },[jobId,ctx?.client,active,pollRetry])
  async function run(actionFn:()=>Promise<void>){
    if(action.current)return
    action.current=true;setBusy(true);setNotice(null)
    try{await actionFn()}catch(e){if(mounted.current)setNotice(failureNotice(e))}
    finally{action.current=false;if(mounted.current)setBusy(false)}
  }
  function changeType(t:StudioType){setType(t);setCount(1);setParams({});setReference('');setSource('');setFirstFrame('');setLastFrame('');setQuote(null)}
  function changeTier(t:VideoTier) {
    setTier(t);setQuote(null)
    if(t!=='upscale')setSize(t==='preview'?0:2)
  }
  function selectOutputForUpscale(id:string){setUpscaleSource(id);changeTier('upscale')}
  function mediaLabel(m:Schemas['Media'],i:number){return m.origin==='UPLOAD'?(m.expires_at?'Uploaded '+m.kind.toLowerCase()+' preview · '+m.id.slice(-6):'Sample '+(m.kind==='VIDEO'?'video':'reference image')):'Demo '+m.kind.toLowerCase()+' output '+i}
  async function requestQuote(e:FormEvent){
    e.preventDefault()
    if(!ctx||!canQuote||active)return
    await run(async()=>{
      setQuote(null)
      const value=await ctx.client.api.call('quoteGeneration',{path:{org_id:ctx.org},body:input})
      setClock(Date.now());setQuote({value,fingerprint,key:crypto.randomUUID()})
    })
  }
  async function generate(){
    if(!ctx||!locked||active||gated)return
    await run(async()=>{
      const current=await ctx.client.api.call('submitGeneration',{path:{org_id:ctx.org},headers:{'Idempotency-Key':locked.key},body:{quote_id:locked.value.id}})
      setJob(current);setSubmittedInput(locked.value.input);setQuote(null)
      const balance=await ctx.client.api.call('getCreditBalance',{path:{org_id:ctx.org}})
      setCtx(prev=>prev?{...prev,balance}:prev)
    })
  }
  async function cancel(){
    if(!ctx||!job?.can_cancel)return
    const id=job.id
    await run(async()=>{
      const current=await ctx.client.api.call('cancelGeneration',{path:{org_id:ctx.org,job_id:id},headers:{'Idempotency-Key':crypto.randomUUID()}})
      setJob(prev=>prev?.id===current.id&&prev.revision>current.revision?prev:current)
      setPollRetry(n=>n+1)
    })
  }
  const balance=ctx?.balance
  const available=balance?(funding==='PAID'?balance.paid_available_units:balance.promotional_available_units):0
  return <section className="foundation-page studio-page">
    <div className="page-heading"><h1>{video?'Video studio':initialType==='IMAGE_UPSCALE'?'Image upscale':'Image studio'}</h1><p>Explore the contract-backed {video?'video':'image'} workflow. Demo only — no uploads, real generation, credits or GPU charges.</p></div>
    {!ctx && <div className="panel" role="status">{notice?<><p>{notice.message}</p><button className="secondary" onClick={()=>{setNotice(null);setReload(n=>n+1)}}>Retry studio</button></>:'Loading demo model catalog…'}</div>}
    {ctx && <div className="studio-layout">
      <div className="panel studio-controls">
        {video&&<><h2 className="studio-section-heading">Generation workflow</h2><div className="studio-tabs video-tier-tabs" aria-label="Video quality workflow">
          {(['preview','full','upscale'] as const).map(t=><button type="button" key={t} aria-pressed={tier===t} disabled={busy||active} onClick={()=>changeTier(t)}>{t==='preview'?'Low-resolution preview':t==='full'?'Direct full quality':'Source-based upscale'}</button>)}
        </div></>}
        {gated?<div className="studio-upscale-gate">
          <h3>Upscale an existing video</h3><p>Use a completed preview or sample source. Preserve the original timing, motion and composition rather than regenerating from a prompt.</p>
          <label>Video source<select value={upscaleSource} onChange={e=>setUpscaleSource(e.target.value)}><option value="">Select video source</option>{videoMedia.map((m,i)=><option value={m.id} key={m.id}>{mediaLabel(m,i)}</option>)}</select></label>
          {upscaleSource&&<div className="studio-source-details"><strong>Selected source</strong><p>{upscaleSource===job?.outputs[0]?.asset_id&&submittedInput?submittedInput.width+' × '+submittedInput.height+' · '+(submittedInput.duration_ms??0)/1000+'s · '+submittedInput.aspect_ratio:'Source dimensions and duration require verified media metadata.'}</p><small>Source ID: {upscaleSource}</small></div>}
          <label>Example target resolution<select value={upscaleTarget} onChange={e=>setUpscaleTarget(e.target.value)}><option>1080p</option><option>4K</option></select></label>
          <div className="studio-error" role="note"><strong>Upscale not enabled yet</strong><p>Frozen API v1.0.0 has no dedicated video-upscale capability. Eligibility, fidelity and incremental credit quote require approved contract representation and model benchmarks. No credit is reserved or job submitted here.</p></div>
          <button className="primary" disabled>Upscale unavailable</button>
        </div>:<>
        <div className="studio-tabs" aria-label="Studio mode">{(['simple','advanced'] as const).map(m=><button key={m} type="button" aria-pressed={mode===m} disabled={busy||active} onClick={()=>setMode(m)}>{statusLabel(m)}</button>)}</div>
        <form onSubmit={e=>void requestQuote(e)}>
          <fieldset disabled={busy||active}>
            <legend className="studio-label">Workflow</legend><Link className="public-inline-link" to="/library">Add or manage reference previews</Link>
            <label>Project (optional)<select value={project} onChange={e=>setProject(e.target.value)}><option value="">Personal library only</option>{ctx.projects.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
            <div className="studio-tabs">{types.map(t=><button type="button" key={t} aria-pressed={type===t} onClick={()=>changeType(t)}>{labels[t]}</button>)}</div>
            {!textOnly&&<label>{type==='VIDEO_TO_VIDEO'?'Source video':'Source image'}<select value={source} required onChange={e=>setSource(e.target.value)}><option value="">Select a sample source</option>{sourceItems.map((m,i)=><option key={m.id} value={m.id}>{mediaLabel(m,i)}</option>)}</select></label>}
            {type!=='IMAGE_UPSCALE'&&<><label>Prompt<textarea aria-label="Prompt" required maxLength={20000} value={prompt} placeholder="Describe your visual idea…" onChange={e=>setPrompt(e.target.value)} rows={5}/></label>
              <label>Reference image (optional)<select value={reference} onChange={e=>setReference(e.target.value)}><option value="">None</option>{imageMedia.map((m,i)=><option key={m.id} value={m.id}>{mediaLabel(m,i)}</option>)}</select></label></>}
            {video&&type==='IMAGE_TO_VIDEO'&&<><label>First frame (optional)<select value={firstFrame} onChange={e=>setFirstFrame(e.target.value)}><option value="">Automatic</option>{imageMedia.map((m,i)=><option key={m.id} value={m.id}>{mediaLabel(m,i)}</option>)}</select></label><label>Last frame (optional)<select value={lastFrame} onChange={e=>setLastFrame(e.target.value)}><option value="">Automatic</option>{imageMedia.map((m,i)=><option key={m.id} value={m.id}>{mediaLabel(m,i)}</option>)}</select></label></>}
            <label>Aspect ratio &amp; resolution<select value={size} onChange={e=>setSize(Number(e.target.value))}>{video?videoSizes.map((s,i)=>s.tier===tier?<option key={s.name} value={i}>{s.name}</option>:null):imageSizes.map((s,i)=><option key={s.name} value={i}>{s.name}</option>)}</select></label>
            {video&&<label>Duration<select value={duration} onChange={e=>setDuration(Number(e.target.value))}>{videoDurations.map(d=><option key={d} value={d}>{d/1000} seconds</option>)}</select></label>}
            <label>Funding<select value={funding} onChange={e=>{setFunding(e.target.value as Schemas['FundingClass']);setCount(1)}}><option value="PROMOTIONAL">Promotional credits</option><option value="PAID">Paid credits</option></select></label>
            <label>Outputs<select value={Math.min(count,maxCount)} onChange={e=>setCount(Number(e.target.value))}>{Array.from({length:maxCount},(_,i)=><option key={i+1} value={i+1}>{i+1}</option>)}</select></label>
            {funding==='PROMOTIONAL'&&<p className="studio-muted">Promotional credits: one output per generation. Never mixed with paid credits.</p>}
            {mode==='advanced'&&<div className="studio-advanced">
              <label>Model selection<select value={selection} onChange={e=>setSelection(e.target.value)}><option value="AUTO">Automatic</option><option value="MANUAL">{model?.name??'Unavailable model'}</option></select></label>
              {type!=='IMAGE_UPSCALE'&&<label>Negative prompt<textarea aria-label="Negative prompt" rows={2} maxLength={20000} value={negative} onChange={e=>setNegative(e.target.value)}/></label>}
              {Object.entries(properties).map(([key,property])=><label key={key}>{statusLabel(key)}{property.enum?<select value={params[key]??''} onChange={e=>setParams(prev=>{const next={...prev};if(e.target.value==='')delete next[key];else next[key]=e.target.value;return next})}><option value="">Automatic</option>{property.enum.map(v=><option key={v} value={v}>{statusLabel(v)}</option>)}</select>:<input type="number"  min={property.minimum} max={property.maximum} step={property.type==='integer'?1:0.1} placeholder={property.default!==undefined?String(property.default):'Automatic'} value={params[key]??''} onChange={e=>setParams(prev=>{const next={...prev};if(e.target.value==='')delete next[key];else next[key]=Number(e.target.value);return next})}/>}</label>)}
            </div>}
          </fieldset>
          <div className="studio-cost"><span>Available demo credits</span><strong>{credits(available)}</strong></div>
          <button className="secondary" type="submit" disabled={!canQuote||busy||active}>Get credit quote</button>
        </form>
        {locked?<div className="studio-quote"><div className="studio-cost"><span>Maximum demo charge</span><strong>{credits(locked.value.max_credit_units)} credits</strong></div><p>Expires in {Math.max(0,Math.ceil((Date.parse(locked.value.expires_at)-clock)/1000))}s · {locked.value.retention_seconds===86400?'24h retention':'7-day demo retention'}</p><button className="primary" disabled={busy||active||available<locked.value.max_credit_units} onClick={()=>void generate()}>Generate mock {video?'video':'image'}</button>{available<locked.value.max_credit_units&&<p>Not enough credits in this funding class.</p>}</div>:quote&&<p>Quote expired or settings changed. Get a new quote.</p>}
        </>}{notice&&<div className="studio-error" role="alert">{notice.message}{notice.requestId&&<small>Request ID: {notice.requestId}</small>}{active&&<button type="button" className="secondary" onClick={()=>{setNotice(null);setPollRetry(n=>n+1)}}>Refresh job status</button>}</div>}
      </div>
      <div className="panel studio-preview">
        <h2>Output preview</h2>
        {job?<><div className="studio-job" role="status"><strong>{statusLabel(job.status)}</strong><span>{job.stage?statusLabel(job.stage):' '}</span>{job.progress_percent!==null&&<progress aria-label="Job progress" max={100} value={job.progress_percent}/>}</div>
          {job.can_cancel&&<button type="button" className="secondary" disabled={busy} onClick={()=>void cancel()}>Cancel demo job</button>}
          {active&&!job.can_cancel&&<p>Cancellation closed: inference/finalization boundary reached.</p>}
          {job.status==='FAILED'&&<p>Demo job failed. Reserved demo credits restored.</p>}
          {job.status==='CANCELLED'&&<p>Demo job cancelled. Reserved demo credits released.</p>}
          {job.status==='COMPLETED'&&<div className="studio-results">{job.outputs.filter(o=>o.status==='SUCCEEDED'&&o.asset_id).map((o,i)=><figure key={o.output_no}><img src={video?drive:examples[i%examples.length]} alt={video?'Illustrative video storyboard, not generated video':'Illustrative sample output, not generated from your prompt'}/><figcaption>Output {o.output_no+1} · {video?'illustrative storyboard':'illustrative sample'}</figcaption>
            {video&&o.asset_id&&<button type="button" className="secondary studio-upscale-action" onClick={()=>selectOutputForUpscale(o.asset_id!)}>Use source for upscale</button>}</figure>)}</div>}
          {video&&job.status==='COMPLETED'&&submittedInput&&<p>Source: {submittedInput.width} × {submittedInput.height} · {(submittedInput.duration_ms??0)/1000}s · {submittedInput.aspect_ratio}. No actual motion rendered.</p>}
          {job.charged_credit_units!==null&&<p>Final demo charge: {credits(job.charged_credit_units)} credits.</p>}
          {active&&<div className="studio-placeholder">Mock job is running. No actual model or GPU is being used.</div>}
        </>:<div className="studio-placeholder"><img src={video?drive:hero} alt="Illustrative creative workspace sample"/><p>Request a quote and generate a sample preview.</p></div>}
        <p className="studio-muted">{video?'Storyboard shown is an existing illustrative image, not a playable or generated video.':'Images shown are existing illustrative assets, not generated or upscaled by a model.'} Demo media, jobs and credits are shared across this workspace until reload or clear; real persistence comes later.</p>
      </div>
    </div>}
  </section>
}
