import { Link } from 'react-router-dom'
import { AccessCards } from './public/AccessCards'
import hero from '../../../../design/phase-3/prototype/assets/blue-horizon.webp'
import product from '../../../../design/phase-3/prototype/assets/cobalt-product.webp'
import drive from '../../../../design/phase-3/prototype/assets/night-drive.webp'

export function Landing() {
  return <>
    <section className="hero">
      <img className="hero-art" src={hero} alt="" fetchPriority="high" />
      <div className="hero-copy">
        <p className="eyebrow">AI creative workspace</p>
        <h1>Make the <span>unimagined.</span></h1>
        <p>Create, refine and organize your visual ideas in one workspace. Explore image and video workflows, guided controls and reusable creative assets.</p>
        <div className="actions"><Link className="primary" to="/app">Start creating</Link><Link className="secondary" to="/features">Explore tools</Link></div>
      </div>
    </section>
    <section className="marketing-section">
      <h2>Choose your creative workflow</h2>
      <div className="feature-grid">
        <article className="feature-card"><img src={product} loading="lazy" decoding="async" alt="Illustrative blue product concept" /><div><h3>Image studio</h3><p>Text and reference-based image creation.</p><Link to="/studio/image">Explore studio →</Link></div></article>
        <article className="feature-card"><img src={drive} loading="lazy" decoding="async" alt="Illustrative sports car storyboard" /><div><h3>Video studio</h3><p>Preview-first and full-quality video workflows.</p><Link to="/studio/video">Explore studio →</Link></div></article>
        <article className="feature-card"><img src={hero} loading="lazy" decoding="async" alt="Illustrative blue landscape" /><div><h3>Projects & media</h3><p>Organize work and return to your creative ideas.</p><Link to="/projects">Explore workspace →</Link></div></article>
      </div>
      <p className="public-note">Illustrative artwork — mock outputs, not live generation. Image-first launch; video workflows depend on model and GPU validation.</p>
    </section>
    <section className="marketing-section public-mode-section">
      <h2>From first idea to final composition</h2>
      <div className="public-card-grid dual-grid"><article className="panel"><h3>Simple mode</h3><p>Start with a prompt and guided controls. Explore the creative direction before refining details.</p><Link className="public-inline-link" to="/studio/image">Try guided creation →</Link></article><article className="panel"><h3>Advanced mode</h3><p>Adjust supported image and video parameters, references and frames. Explore a low-resolution video preview before gated source-upscale review.</p><Link className="public-inline-link" to="/studio/video">Explore video controls →</Link></article></div>
    </section>
    <section className="marketing-section"><h2>Choose how you create</h2><p>Promotional access, recurring subscriptions and independent purchased credits. Final commercial rates are pending.</p><AccessCards/><div className="actions"><Link className="secondary" to="/pricing">Compare access options</Link></div></section>
    <section className="marketing-section"><div className="panel public-cta"><div><h2>Your next idea starts here.</h2><p>Explore the mock workspace without creating a real account.</p></div><Link className="primary" to="/login">Sign in to demo</Link></div></section>
  </>
}
