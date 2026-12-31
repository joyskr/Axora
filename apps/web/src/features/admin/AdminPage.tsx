import { useEffect,useRef,useState } from 'react'
import { Link } from 'react-router-dom'
import { failureNotice } from '../../api/client'
import { adminRoles } from '../../api/admin-permissions'
import { currentAdminPersona,getAdminPreview,switchAdminPersona } from '../../api/admin-session'
import type { AdminPersona } from '../../api/admin-mock'
import { adminNavigation } from '../../lib/navigation'

type Client=Awaited<ReturnType<typeof getAdminPreview>>
type Action={label:string;disabled?:boolean;decisions?:string[];number?:{label:string;value:number};perform:(client:Client,reason:string,decision:string,value:number)=>Promise<string>}
type Row={id:string;name:string;status:string;summary:string;details?:Record<string,unknown>;action?:Action}
type Group={title:string;rows:Row[];note?:string}
type Data={groups:Group[];metrics?:{label:string;value:string|number}[]}
const query={limit:100}
const headers=()=>({'Idempotency-Key':crypto.randomUUID()})
const label=(s:string)=>s.toLowerCase().replaceAll('_',' ').replace(/^./,x=>x.toUpperCase())
const date=(s:string|null)=>s?new Date(s).toLocaleString('en-IN'):'Not available'
const short=(s:string)=>s.slice(-12)
const integer=(n:number)=>n.toLocaleString('en-IN')
const reasonText='Reason required. Stages only an isolated fictional record; no real service change.'
const noPublish='Unpublished fixture definitions. Publication and customer entitlements remain disabled.'
const group=(title:string,rows:Row[],note?:string):Group=>({title,rows,note})
type Version<T>={id:string;version:number;status:string;definition:T;effective_at:string|null;published_at:string|null}
function versionRow<T extends Record<string,unknown>>(v:Version<T>,name:string,summary:string,action?:Action):Row{
  return {id:v.id,name,status:v.status,summary,details:{version:v.version,effective_at:v.effective_at,published_at:v.published_at,...v.definition},action}
}
async function read(client:Client,route:string):Promise<Data>{
  const {api,persona}=client
  const has=(r:typeof adminRoles[number])=>persona==='COMBINED'||persona===r
  switch(route){
    case '/admin':{
      const [jobs,workers,analytics,cases]=await Promise.all([has('TECHNICAL_ADMIN')?api.call('adminJobs',{query}):null,has('TECHNICAL_ADMIN')?api.call('adminWorkers',{query}):null,has('FINANCE_ADMIN')?api.call('adminAnalytics'):null,has('CONTENT_MODERATOR')?api.call('adminModerationCases',{query}):null])
      const metrics:Data['metrics']=[{label:'Fixture jobs',value:jobs?.items.length??'Not in scope'},{label:'Available mock workers',value:workers?.items.filter(w=>w.available).length??'Not in scope'},{label:'Open moderation cases',value:cases?.items.filter(c=>c.status==='OPEN').length??'Not in scope'},{label:'Verified revenue',value:analytics?'₹0 · demo':'Not in scope'}]
      return {groups:[],metrics}
    }
    case '/admin/jobs':{
      const jobs=(await api.call('adminJobs',{query})).items
      return {groups:[group('Job queue',jobs.map(j=>({id:j.id,name:'Job '+short(j.id),status:j.status,summary:(j.stage?label(j.stage):'No active stage')+' · '+(j.progress_percent===null?'No percentage':j.progress_percent+'%'),details:{revision:j.revision,reserved_units:j.reserved_credit_units,charged_units:j.charged_credit_units,accepted_at:j.accepted_at,error_code:j.error_code,can_cancel:j.can_cancel},action:{label:j.can_cancel?'Stage cancellation':'Cancellation unavailable',disabled:!j.can_cancel,perform:async({api},reason)=>{const result=await api.call('adminCancelJob',{path:{job_id:j.id},headers:headers(),body:{reason}});return 'Fictional job status: '+label(result.status)+'. No customer job or credit ledger changed.'}}})),'Finalization closes the cancellation boundary. Executions, retries and actual worker commands are backend work.')]}
    }
    case '/admin/workers':{
      const [workers,providers,budgets]=await Promise.all([api.call('adminWorkers',{query}),api.call('adminListGpuProviders',{query}),api.call('adminListGpuBudgets',{query})])
      return {groups:[group('Worker registry',workers.items.map(w=>({id:w.id,name:'Worker '+short(w.id),status:w.status,summary:w.available?'Synthetic worker available':'Offline / unavailable',details:{provider_id:w.provider_id,last_seen_at:w.last_seen_at,...w.capabilities}})),'No real GPU attached. Drain, stop, enable and provision actions are disabled.'),
        group('Provider configuration',providers.items.map(v=>versionRow(v,v.definition.code,v.definition.kind+' · fixture only')),noPublish),
        group('GPU spending caps',budgets.items.map(v=>versionRow(v,v.definition.scope,'₹0 hourly / daily / monthly · provisioning disabled',{label:'Stage zero-budget draft',perform:async({api},reason)=>{const x=await api.call('adminCreateGpuBudgets',{headers:headers(),body:{definition:v.definition,reason}});return 'Draft v'+x.version+' saved to isolated preview.'}})),'Only zero-cost, zero-worker drafts are allowed in this preview.')]}
    }
    case '/admin/users':{
      const users=(await api.call('adminUsers',{query})).items
      return {groups:[group('Redacted synthetic users',users.map(u=>({id:u.id,name:u.email_redacted,status:u.status,summary:'Created '+date(u.created_at)})),'No raw customer email, profile details or private media. No role or suspension action can be executed.')]}
    }
    case '/admin/access':return {groups:[]}
    case '/admin/models':{
      const models=(await api.call('adminListModels',{query})).items
      return {groups:[group('Model registry',models.map(v=>versionRow(v,v.definition.name,label(v.definition.license_status)+' license · '+v.definition.capabilities.length+' fixture capabilities')), 'License and benchmark verification pending. Byte fields are schema placeholders, not hardware requirements. Model publication disabled.')]}
    }
    case '/admin/pricing':{
      const [pricing,packs,promos]=await Promise.all([api.call('adminListPricing',{query}),api.call('adminListCreditPacks',{query}),api.call('adminListPromotions',{query})])
      return {groups:[group('Model pricing drafts',pricing.items.map(v=>versionRow(v,'Pricing v'+v.version,v.definition.base_credit_units/1000+' demo credits / quoted output',{label:'Stage pricing draft',number:{label:'Base credit units (1,000 = 1 credit)',value:v.definition.base_credit_units},perform:async({api},reason,_decision,value)=>{const x=await api.call('adminCreatePricing',{headers:headers(),body:{reason,definition:{...v.definition,base_credit_units:value}}});return 'Pricing draft v'+x.version+' created. Live prices unchanged.'}})),noPublish),
        group('Independent credit pack drafts',packs.items.map(v=>versionRow(v,'Pack v'+v.version,v.definition.units/1000+' credits · fixture amount only')),noPublish),
        group('Promotional budgets',promos.items.map(v=>versionRow(v,v.definition.code,v.definition.grant_units+' units · '+v.definition.validity_seconds/3600+'h example validity')),'Promotional and paid funding stay isolated. No credit grant or adjustment is enabled.')]}
    }
    case '/admin/subscriptions':{
      const plans=(await api.call('adminListPlans',{query})).items
      return {groups:[group('Subscription plan versions',plans.map(v=>versionRow(v,v.definition.name,v.definition.allocation_units/1000+' demo credits · '+label(v.definition.allocation_frequency),{label:'Stage plan draft',number:{label:'Example allocation units',value:v.definition.allocation_units},perform:async({api},reason,_decision,value)=>{const x=await api.call('adminCreatePlans',{headers:headers(),body:{definition:{...v.definition,allocation_units:value},reason}});return 'Plan draft v'+x.version+' created. Existing paid periods unaffected.'}})), 'Published plan pricing and paid periods are protected; no preview draft changes customer subscriptions.')]}
    }
    case '/admin/payments':{
      const [reconciliation,refunds,chargebacks,taxes]=await Promise.all([api.call('adminReconciliation',{query}),api.call('adminRefunds',{query}),api.call('adminChargebacks',{query}),api.call('adminListTaxRules',{query})])
      return {groups:[group('Reconciliation',reconciliation.items.map(r=>({id:r.id,name:'Record '+short(r.id),status:r.status,summary:r.reason,details:{payment_id:r.payment_id}}))),
        group('Exceptional refunds',refunds.items.map(r=>({id:r.id,name:'Refund '+short(r.id),status:r.status,summary:r.currency+' '+r.amount_minor/100})),'No voluntary monetary refunds; mandatory exceptions require authorized verification. No funds move here.'),
        group('Chargebacks',chargebacks.items.map(c=>({id:c.id,name:'Chargeback '+short(c.id),status:c.status,summary:c.deficit_units+' deficit units'})),'Transaction-level freeze/reconciliation only in future live services.'),
        group('Tax rule drafts',taxes.items.map(v=>versionRow(v,v.definition.jurisdiction,'No verified tax rates configured')),noPublish)]}
    }
    case '/admin/storage':{
      const retention=(await api.call('adminListRetention',{query})).items
      return {groups:[group('Retention policy versions',retention.map(v=>versionRow(v,v.definition.code,v.definition.retention_seconds/3600+'h example · '+integer(v.definition.quota_bytes)+' B fixture quota')),'Promotional output: 24 hours; eligible free-account paid-credit output initially 7 days; paid plan policy configurable. Lower storage quotas require eligibility. No cleanup or quota changes enabled.')]}
    }
    case '/admin/deletions':{
      const deletions=(await api.call('adminDeletions',{query})).items
      return {groups:[group('Account lifecycle',deletions.map(d=>({id:d.id,name:'Record '+short(d.id),status:d.status,summary:'Recovery deadline: '+date(d.recovery_deadline),details:{deactivated_at:d.deactivated_at,recovery_deadline:d.recovery_deadline},action:{label:d.status==='DEACTIVATED'?'Recovery window protected':'Cleanup disabled',disabled:true,perform:async()=>''}})),'Verified deletion has one 30-day recovery window; irreversible asynchronous cleanup is never triggered by this UI.')]}
    }
    case '/admin/moderation':{
      const [cases,appeals,policies]=await Promise.all([api.call('adminModerationCases',{query}),api.call('adminAppeals',{query}),api.call('adminListModerationPolicies',{query})])
      return {groups:[group('Moderation cases',cases.items.map(c=>({id:c.id,name:'Case '+short(c.id),status:c.status,summary:'Deadline '+date(c.review_deadline),details:{outcome:c.outcome},action:{label:'Stage case review',disabled:c.status==='RESOLVED',decisions:['ALLOW','BLOCK'],perform:async({api},reason,decision)=>{const x=await api.call('adminReviewCase',{path:{case_id:c.id},headers:headers(),body:{reason,decision:decision as 'ALLOW'|'BLOCK'}});return 'Fictional case '+label(x.status)+'. No real content decision.'}}}))),
        group('Appeals',appeals.items.map(a=>({id:a.id,name:'Appeal '+short(a.id),status:a.status,summary:'Created '+date(a.created_at),details:{action_id:a.action_id},action:{label:'Stage appeal review',disabled:a.status==='UPHELD'||a.status==='OVERTURNED',decisions:['UPHOLD','OVERTURN'],perform:async({api},reason,decision)=>{const x=await api.call('adminReviewAppeal',{path:{appeal_id:a.id},headers:headers(),body:{reason,decision:decision as 'UPHOLD'|'OVERTURN'}});return 'Fictional appeal '+label(x.status)+'. No enforcement executed.'}}})), 'No private customer media is available in this preview.'),
        group('Moderation policy drafts',policies.items.map(v=>versionRow(v,v.definition.policy_ref,'Policy v'+v.definition.policy_version)),noPublish)]}
    }
    case '/admin/flags':return {groups:[]}
    case '/admin/analytics':{
      const result=await api.call('adminAnalytics')
      return {metrics:Object.entries(result.metrics).filter(([k])=>k!=='demo_only'&&k!=='currency').map(([k,v])=>({label:label(k),value:typeof v==='number'?v:String(v)})),groups:[group('Reporting period', [{id:'report',name:'Synthetic reporting window',status:'PREVIEW',summary:date(result.from)+' – '+date(result.to)}], 'No actual revenue, cost, or commercial usage measurements. Monetary metrics are minor units.')]}
    }
    case '/admin/audit':{
      const audit=(await api.call('adminAudit',{query})).items
      return {groups:[group('Staged action audit',audit.map(a=>({id:a.id,name:a.action.replace('PREVIEW_',''),status:'PREVIEW',summary:a.reason??'No reason',details:{target_id:a.target_id,actor_id:a.actor_id,occurred_at:a.occurred_at}})),'Append-only in-memory preview records, not real immutable production audit logs.')]}
    }
    default:return {groups:[]}
  }
}

export default function AdminPage({route,title}:{route:string;title:string}){
  const [data,setData]=useState<Data|null>(null),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[rev,setRev]=useState(0)
  const [filter,setFilter]=useState(''),[stateFilter,setStateFilter]=useState('ALL'),[inspect,setInspect]=useState<Row|null>(null),[stage,setStage]=useState<{row:Row;action:Action}|null>(null),[reason,setReason]=useState(''),[decision,setDecision]=useState(''),[value,setValue]=useState(''),[persona,setPersona]=useState<AdminPersona>(currentAdminPersona),[flag,setFlag]=useState('demo_video_preview'),[flagValue,setFlagValue]=useState('false')
  const actionLock=useRef(false),reviewPanel=useRef<HTMLElement>(null)
  useEffect(()=>{let live=true;setError('');setData(null);getAdminPreview().then(c=>read(c,route)).then(d=>{if(live)setData(d)}).catch(e=>{if(live)setError(failureNotice(e).message)});return()=>{live=false}},[route,rev])
  const statuses=[...new Set(data?.groups.flatMap(g=>g.rows.map(r=>r.status))??[])]
  async function run(fn:(client:Client)=>Promise<string>){
    if(actionLock.current)return;actionLock.current=true;setBusy(true);setError('');setNotice('')
    try{const client=await getAdminPreview();setNotice(await fn(client));setData(await read(client,route));setStage(null);setInspect(null);setReason('')}
    catch(e){setError(failureNotice(e).message)}
    finally{setBusy(false);actionLock.current=false}
  }
  function openStage(row:Row,action:Action){setStage({row,action});setReason('');setDecision(action.decisions?.[0]??'');setValue(String(action.number?.value??0));requestAnimationFrame(()=>reviewPanel.current?.focus())}
  const canFlag=persona==='COMBINED'||persona==='TECHNICAL_ADMIN'
  return <section className="foundation-page admin-page">
    <div className="page-heading"><h1>{title}</h1><p>Isolated synthetic administration preview · {persona==='COMBINED'?'Combined fixture roles':label(persona)}. No real privileges, customer data, payments or infrastructure.</p></div>
    {route!=='/admin/access'&&<div className="actions admin-top"><Link className="secondary" to="/admin/access">Preview access scope</Link><button className="secondary" disabled={busy} onClick={()=>{setInspect(null);setStage(null);setRev(r=>r+1)}}>Refresh preview</button></div>}
    {error&&<div className="studio-error" role="alert">{error} <Link to="/admin/access">View synthetic role scope</Link></div>}
    {notice&&<p role="status" className="mock-status">{notice}</p>}
    {!data&&!error&&<p role="status">Loading synthetic administrative data…</p>}
    {route==='/admin/access'&&<div className="panel"><h2>Access & MFA simulation</h2><p>Each isolated preview automatically completes a synthetic login and MFA challenge. No actual MFA or permissions are granted. Super Admin alone has only audit/role-assignment scope, not all operational permissions.</p><form className="workspace-form" onSubmit={e=>{e.preventDefault();void run(async()=>{await switchAdminPersona(persona);setRev(r=>r+1);return 'Synthetic persona changed; previous fictional preview records reset.'})}}><label>Preview persona<select value={persona} onChange={e=>setPersona(e.target.value as AdminPersona)}><option value="COMBINED">Combined demo roles</option>{adminRoles.map(r=><option key={r} value={r}>{label(r)}</option>)}</select></label><button className="primary" disabled={busy}>Switch preview persona</button></form><p>Active preview: {label(currentAdminPersona())}. Role assignment, session revocation and real MFA setup are unavailable.</p><Link className="secondary" to="/admin">Return to operations overview</Link></div>}
    {data?.metrics&&<div className="billing-metrics">{data.metrics.map(m=><article className="panel" key={m.label}><p>{m.label}</p><h2>{m.value}</h2></article>)}</div>}
    {route==='/admin'&&<div className="quick-grid">{adminNavigation.filter(n=>n.to!=='/admin').map(n=><Link key={n.to} className="panel quick-link" to={n.to}>{n.label}<span aria-hidden="true">→</span></Link>)}</div>}
    {route==='/admin/flags'&&<div className="panel"><h2>Isolated feature switches</h2><p>No feature-flag list operation exists in the frozen contract. Stage only named fixture flags; generation availability and customer settings are unchanged.</p><form className="workspace-form" onSubmit={e=>{e.preventDefault();void run(async({api})=>{const x=await api.call('adminFeatureFlag',{path:{key:flag},headers:headers(),body:{enabled:flagValue==='true',reason:reason.trim()}});return x.key+': '+(x.enabled?'enabled':'disabled')+' in isolated preview only.'})}}><label>Demo feature<select value={flag} onChange={e=>setFlag(e.target.value)}><option value="demo_video_preview">Video preview fixture</option><option value="demo_bulk_preview">Bulk preview fixture</option></select></label><label>Desired state<select value={flagValue} onChange={e=>setFlagValue(e.target.value)}><option value="false">Disabled</option><option value="true">Enabled</option></select></label><label>Review reason<input required maxLength={500} value={reason} onChange={e=>setReason(e.target.value)}/></label><button className="primary" disabled={busy||!canFlag||!reason.trim()}>Stage demo flag</button></form>{!canFlag&&<p>Technical Admin scope required.</p>}</div>}
    {data&&data.groups.length>0&&<><div className="panel workspace-form"><label>Search records<input value={filter} onChange={e=>setFilter(e.target.value)} placeholder="Name, ID, status"/></label><label>Filter status<select value={stateFilter} onChange={e=>setStateFilter(e.target.value)}><option value="ALL">All statuses</option>{statuses.map(s=><option key={s} value={s}>{label(s)}</option>)}</select></label></div>
      {data.groups.map(g=>{const rows=g.rows.filter(r=>(stateFilter==='ALL'||r.status===stateFilter)&&[r.id,r.name,r.status,r.summary].some(x=>x.toLowerCase().includes(filter.trim().toLowerCase())));return <section className="panel admin-group" key={g.title}><h2>{g.title}</h2>{g.note&&<p>{g.note}</p>}{rows.length===0?<p>No matching synthetic records.</p>:<div className="billing-table-wrap" tabIndex={0} role="region" aria-label={g.title+' table'}><table><thead><tr><th>Record</th><th>Status</th><th>Details</th><th>Actions</th></tr></thead><tbody>{rows.map(r=><tr key={r.id}><td>{r.name}<small className="media-id admin-record-id">{r.id}</small></td><td><span className="admin-status">{label(r.status)}</span></td><td>{r.summary}</td><td><div className="admin-row-actions"><button className="secondary compact" onClick={()=>{setInspect(r);setStage(null);requestAnimationFrame(()=>reviewPanel.current?.focus())}}>Inspect</button>{r.action&&<button className="secondary compact" disabled={busy||r.action.disabled} onClick={()=>openStage(r,r.action!)}>{r.action.label}</button>}</div></td></tr>)}</tbody></table></div>}</section>})}
    </>}
    {(inspect||stage)&&<section className="panel admin-review" tabIndex={-1} ref={reviewPanel} aria-label={stage?'Staged review':'Record detail'}><div className="actions"><h2>{stage?stage.action.label:inspect?.name}</h2><button className="secondary" disabled={busy} onClick={()=>{setInspect(null);setStage(null)}}>Close detail</button></div><p>{(stage?.row??inspect)?.summary}</p>{inspect&&<dl className="admin-details">{Object.entries(inspect.details??{id:inspect.id,status:inspect.status}).map(([k,v])=><div key={k}><dt>{label(k)}</dt><dd>{v===null?'—':typeof v==='object'?JSON.stringify(v):String(v)}</dd></div>)}</dl>}{stage&&<form className="workspace-form admin-stage-form" onSubmit={e=>{e.preventDefault();void run(c=>stage.action.perform(c,reason.trim(),decision,Number(value)))}}><p>{reasonText}</p>{stage.action.decisions&&<label>Review decision<select value={decision} onChange={e=>setDecision(e.target.value)}>{stage.action.decisions.map(d=><option key={d} value={d}>{label(d)}</option>)}</select></label>}{stage.action.number&&<label>{stage.action.number.label}<input type="number" min={1} max={100000000} step={1} required value={value} onChange={e=>setValue(e.target.value)}/></label>}<label>Review reason<textarea required maxLength={500} value={reason} onChange={e=>setReason(e.target.value)} rows={3}/></label><button className="primary" disabled={busy||!reason.trim()||(!!stage.action.number&&(!Number.isSafeInteger(Number(value))||Number(value)<1||Number(value)>100000000))}>Confirm staged review</button></form>}</section>}
  </section>
}
