import { Link } from 'react-router-dom'
import { MockWorkspacePanel } from './MockWorkspacePanel'
import hero from '../../../../../design/phase-3/prototype/assets/blue-horizon.webp'

export default function WorkspaceOverview() {
  return <section className="foundation-page">
    <div className="page-heading"><h1>Creative workspace</h1><p>Start a project or explore the approved image and video workflows. Generation is not connected yet.</p></div>
    <div className="workspace-hero"><img src={hero} fetchPriority="high" alt="" /><div><h2>Make your next idea.</h2><p>Choose a studio to explore its mock workflows.</p><div className="actions"><Link className="primary" to="/studio/image">Image studio</Link><Link className="secondary" to="/studio/video">Video studio</Link></div></div></div>
    <MockWorkspacePanel />
    <div className="quick-grid">{[['Projects','/projects'],['Media library','/library'],['Generation history','/history'],['Billing & credits','/billing']].map(([label,to])=><Link key={to} className="panel quick-link" to={to ?? '/app'}>{label}<span aria-hidden="true">→</span></Link>)}</div>
  </section>
}
