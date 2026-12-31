import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { accessOptions, filterHelp, helpTopics } from './content'
import hero from '../../../../../design/phase-3/prototype/assets/blue-horizon.webp'
import product from '../../../../../design/phase-3/prototype/assets/cobalt-product.webp'
import drive from '../../../../../design/phase-3/prototype/assets/night-drive.webp'
import gallery from '../../../../../design/phase-3/prototype/assets/alpine-gallery.webp'

function PublicHeading({title,description}:{title:string;description:string}) {
  return <div className="public-heading"><h1>{title}</h1><p>{description}</p></div>
}
export function AccessCards() {
  return <div className="public-card-grid access-grid">{accessOptions.map(option=><article className="panel access-card" key={option.name}>
    <p className="public-kicker">{option.type}</p><h3>{option.name}</h3><p>{option.description}</p>
    <ul className="public-features">{option.features.map(feature=><li key={feature}>{feature}</li>)}</ul>
  </article>)}</div>
}

const tools=[
  {title:'Image studio',image:product,alt:'Illustrative cobalt product concept',text:'Create from a prompt or reference image. Explore negative prompts, aspect ratio, resolution and eligible paid batch settings.',to:'/studio/image',label:'Explore Image Studio'},
  {title:'Video studio',image:drive,alt:'Illustrative still image of a car at night',text:'Explore text, image and video source workflows, camera controls, first and last frames and preview-first generation. Real video is launch-gated.',to:'/studio/video',label:'Explore Video Studio'},
  {title:'Image upscale',image:gallery,alt:'Illustrative mountain landscape',text:'Select an existing image and review a higher-resolution output workflow. Video upscale remains a source-based, gated review.',to:'/upscale',label:'Explore upscale'},
  {title:'Projects & media',image:hero,alt:'Illustrative cinematic blue landscape',text:'Organize assets, review history, save favorites and reuse prompts and references.',to:'/projects',label:'Explore workspace'},
] as const
export function ToolsPage(){
  return <section className="public-page">
    <PublicHeading title="Creative tools" description="From a first idea to an organized creative project. Explore the approved workflows in a mock workspace."/>
    <div className="public-tool-grid">{tools.map(tool=><article className="feature-card" key={tool.title}><figure><img src={tool.image} alt={tool.alt} loading="lazy"/><figcaption>Illustrative asset · not live output</figcaption></figure><div><h2>{tool.title}</h2><p>{tool.text}</p><Link to={tool.to}>{tool.label} →</Link></div></article>)}</div>
    <section className="public-section"><h2>Two ways to create</h2><div className="public-card-grid dual-grid"><article className="panel"><h3>Simple</h3><p>Start with a prompt and guided model-supported controls.</p></article><article className="panel"><h3>Advanced</h3><p>Refine supported parameters, references and composition settings.</p></article></div></section>
    <p className="public-note">Available models, supported resolutions and real generation quality require benchmarking. Mock images are not produced by the entered prompts.</p>
  </section>
}
export function PricingPage(){
  return <section className="public-page">
    <PublicHeading title="Plans & credits" description="Choose an access model that fits your workflow. Prices, exact allowances and commercial availability are not approved yet."/>
    <AccessCards/>
    <p className="public-note">No live purchase or subscription is available. The signed-in demo billing screen uses arbitrary fixture amounts, not offers.</p>
    <section className="public-section"><h2>How generation credits work</h2><div className="public-card-grid dual-grid">
      <article className="panel"><h3>Paid funding</h3><p>Subscription and purchased credits can fund the same job. Eligible subscription credits settle first, with expiry-aware allocation. Cost is quoted before submission.</p></article>
      <article className="panel"><h3>Promotional funding</h3><p>Keep promotional credits separate. One output per generation; Free-plan promotional output retention is 24 hours.</p></article>
      <article className="panel"><h3>Billing & renewals</h3><p>Monthly and annual billing may be offered. Paid-period pricing stays protected; new rates apply at renewal. Allocation cycles are plan-specific.</p></article>
      <article className="panel"><h3>Changes & cancellation</h3><p>Verified upgrades are immediate for the same billing frequency; downgrades and frequency changes are scheduled. Lower paid-plan storage eligibility is required. Cancel renewal without forfeiting the current paid period.</p></article>
    </div></section>
    <section className="panel public-cta"><div><h2>Review the billing experience</h2><p>Explore the synthetic wallet, sample catalog and pending checkout without a payment.</p></div><Link className="primary" to="/billing">Open demo billing</Link></section>
    <p>Read <Link className="public-inline-link" to="/legal">policy preview</Link> for refund direction, failed-job credit restoration and retention.</p>
  </section>
}
export function HelpPage(){
  const [query,setQuery]=useState('')
  const [category,setCategory]=useState('All')
  const topics=filterHelp(query,category)
  const categories=['All',...new Set(helpTopics.map(topic=>topic.category))]
  return <section className="public-page">
    <PublicHeading title="Help" description="Find answers about studio workflows, credits, billing and account policies in this development preview."/>
    <div className="panel public-help-filter"><label>Search help<input type="search" value={query} onChange={event=>setQuery(event.target.value)} placeholder="Search credits, upscale, retention…"/></label><label>Topic<select value={category} onChange={event=>setCategory(event.target.value)}>{categories.map(value=><option key={value}>{value}</option>)}</select></label><button className="secondary" type="button" onClick={()=>{setQuery('');setCategory('All')}}>Clear filters</button></div>
    <p role="status">{topics.length} matching {topics.length===1?'answer':'answers'}</p>
    <div className="public-faq">{topics.map(topic=><details key={topic.question} className="panel"><summary>{topic.question}</summary><p>{topic.answer}</p></details>)}</div>
    {topics.length===0&&<div className="panel"><h2>No matching answers</h2><p>Try another keyword or clear the filters.</p></div>}
    <section className="panel public-cta"><div><h2>Explore the workspace</h2><p>Try the simulated workflows without real data.</p></div><Link className="secondary" to="/app">Open workspace</Link></section>
  </section>
}
export function LegalPage(){
  return <section className="public-page policy-page">
    <PublicHeading title="Privacy & terms" description="Product policy preview — not final legal documents or commercial terms. Legal review and owner approval are required before launch."/>
    <section className="panel"><h2>Privacy and preview data</h2><p>The current demo keeps fictional accounts, jobs and media in memory. Reload clears demo state; theme preference is stored locally. Do not enter real credentials, customer media or payment details. Production private storage, scoped authorization, signed media transfer and retention enforcement are planned, not active.</p></section>
    <section className="panel"><h2>Credits, payments and refunds</h2><p>Promotional funding cannot mix with paid funding. Eligible subscription and purchased credits can combine. The approved direction is no voluntary monetary refunds for unused discretionary purchases, change of mind or disliked successful output, with mandatory exceptions and applicable rights preserved. Qualifying failed-job credit restoration is separate. No payment is accepted here.</p></section>
    <section className="panel"><h2>Media retention and deletion</h2><p>Free-plan promotional media has 24-hour retention from successful generation; paid policy and storage quotas depend on validated entitlements. The approved account-deletion flow allows verified recovery during a 30-day deactivation window, then irreversible cleanup subject to required retention and reconciliation. These processes are not executable here.</p></section>
    <section className="panel"><h2>Content and commercial usage</h2><p>Use is intended to follow content moderation rules, applicable rights and the selected model’s verified license. The illustrated demo assets are not generation results or a grant of commercial output rights. Available models, licensing and final acceptable-use rules require validation.</p></section>
    <section className="panel"><h2>Before commercial launch</h2><p>Final product identity, operator details, support contacts, privacy notice, terms, refund disclosures and applicable compliance documents have yet to be approved. This page is a design and product-policy summary only.</p></section>
    <Link className="secondary" to="/help">View help</Link>
  </section>
}
export function AuthPage({signup=false}:{signup?:boolean}){
  const navigate=useNavigate()
  const [consent,setConsent]=useState(false)
  const [busy,setBusy]=useState(false)
  const [message,setMessage]=useState('')
  async function continuePreview(){
    if(busy)return
    if(signup){if(consent)setMessage('Registration layout reviewed. No account created, verification sent or terms accepted. Use the synthetic sign-in preview to explore the workspace.');return}
    setBusy(true);setMessage('')
    try {
      const {getDemoWorkspace}=await import('../../api/workspace-session')
      await getDemoWorkspace()
      navigate('/app')
    }catch{setMessage('Synthetic session could not be started. Please retry.');setBusy(false)}
  }
  return <section className="public-page auth-page">
    <div className="auth-layout"><div className="auth-form panel">
      <h1>{signup?'Create account':'Sign in'}</h1><p>{signup?'Review the planned registration experience.':'Enter the synthetic creative workspace.'} Real authentication is not connected.</p>
      <p className="public-note">Sample fields only. Do not enter real credentials. No information is submitted to a server.</p>
      <form onSubmit={event=>{event.preventDefault();void continuePreview()}}>
        {signup&&<label>Display name<input readOnly value="Axora Demo" autoComplete="off"/></label>}
        <label>Email<input type="email" value="demo@axora.invalid" readOnly autoComplete="off"/></label>
        <label>Password<input type="password" value="synthetic-demo-only" readOnly autoComplete="off"/></label>
        {signup&&<label className="auth-check"><input type="checkbox" checked={consent} onChange={event=>setConsent(event.target.checked)}/><span>I have viewed the <Link className="public-inline-link" to="/legal">policy preview</Link>. This is not acceptance of live terms.</span></label>}
        <button className="primary" disabled={busy||(signup&&!consent)} type="submit">{busy?'Starting demo…':signup?'Review sample registration':'Sign in to demo'}</button>
      </form>
      {message&&<p role="status" className="public-note">{message}</p>}
      <p>{signup?'Already exploring Axora?':'New to Axora?'} <Link className="public-inline-link" to={signup?'/login':'/signup'}>{signup?'Sign in':'Create account'}</Link></p>
      {!signup&&<p>Real password recovery, account verification and MFA will be connected during backend development.</p>}
    </div><figure className="auth-art"><img src={hero} alt="Illustrative cinematic blue landscape"/><figcaption>Illustrative artwork · Axora development preview</figcaption></figure></div>
  </section>
}
export function NotFoundPage(){
  return <section className="public-page"><PublicHeading title="Page not found" description="The requested page is not available."/><div className="actions"><Link to="/" className="primary">Back to home</Link><Link to="/help" className="secondary">View help</Link></div></section>
}
