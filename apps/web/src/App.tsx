import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router-dom'
import { PublicLayout, WorkspaceLayout } from './components/Layout'
import { Landing } from './features/pages'
import { adminNavigation } from './lib/navigation'

const WorkspaceOverview = lazy(() => import('./features/workspace/WorkspaceOverview'))
const ToolsPage = lazy(() => import('./features/public/PublicPages').then(m=>({default:m.ToolsPage})))
const PricingPage = lazy(() => import('./features/public/PublicPages').then(m=>({default:m.PricingPage})))
const HelpPage = lazy(() => import('./features/public/PublicPages').then(m=>({default:m.HelpPage})))
const LegalPage = lazy(() => import('./features/public/PublicPages').then(m=>({default:m.LegalPage})))
const AuthPage = lazy(() => import('./features/public/PublicPages').then(m=>({default:m.AuthPage})))
const NotFoundPage = lazy(() => import('./features/public/PublicPages').then(m=>({default:m.NotFoundPage})))
const Projects = lazy(() => import('./features/workspace/WorkspacePages').then(m=>({default:m.Projects})))
const ProjectDetail = lazy(() => import('./features/workspace/WorkspacePages').then(m=>({default:m.ProjectDetail})))
const Library = lazy(() => import('./features/workspace/WorkspacePages').then(m=>({default:m.Library})))
const History = lazy(() => import('./features/workspace/WorkspacePages').then(m=>({default:m.History})))
const Presets = lazy(() => import('./features/workspace/WorkspacePages').then(m=>({default:m.Presets})))
const BillingPage=lazy(()=>import('./features/billing/BillingPage'))
const AccountPage=lazy(()=>import('./features/billing/AccountPage'))
const AdminPage=lazy(()=>import('./features/admin/AdminPage'))
const ImageStudio = lazy(() => import('./features/studio/ImageStudio'))

const LiveRoutes = lazy(() => import('./features/public/LiveRoutes'))

export function App() {
  if (import.meta.env.VITE_AXORA_AUTH_MODE === 'live') return <Suspense fallback={<h1>Loading authentication…</h1>}><LiveRoutes /></Suspense>
  return <Routes>
    <Route element={<PublicLayout />}>
      <Route index element={<Landing />} />
      <Route path="/features" element={<Suspense fallback={<h1>Creative tools</h1>}><ToolsPage /></Suspense>} />
      <Route path="/pricing" element={<Suspense fallback={<h1>Plans &amp; credits</h1>}><PricingPage /></Suspense>} />
      <Route path="/help" element={<Suspense fallback={<h1>Help</h1>}><HelpPage /></Suspense>} />
      <Route path="/legal" element={<Suspense fallback={<h1>Privacy &amp; terms</h1>}><LegalPage /></Suspense>} />
      <Route path="/login" element={<Suspense fallback={<h1>Sign in</h1>}><AuthPage key="login" /></Suspense>} />
      <Route path="/signup" element={<Suspense fallback={<h1>Create account</h1>}><AuthPage key="signup" signup /></Suspense>} />
      <Route path="*" element={<Suspense fallback={<h1>Page not found</h1>}><NotFoundPage /></Suspense>} />
    </Route>
    <Route element={<WorkspaceLayout />}>
      <Route path="/app" element={<Suspense fallback={<h1>Creative workspace</h1>}><WorkspaceOverview /></Suspense>} />
      <Route path="/studio/image" element={<Suspense fallback={<h1>Image studio</h1>}><ImageStudio key="image" /></Suspense>} />
      <Route path="/studio/video" element={<Suspense fallback={<h1>Video studio</h1>}><ImageStudio key="video" initialType="TEXT_TO_VIDEO" /></Suspense>} />
      <Route path="/upscale" element={<Suspense fallback={<h1>Image upscale</h1>}><ImageStudio key="upscale" initialType="IMAGE_UPSCALE" /></Suspense>} />
      <Route path="/projects" element={<Suspense fallback={<h1>Projects</h1>}><Projects/></Suspense>}/>
      <Route path="/library" element={<Suspense fallback={<h1>Media library</h1>}><Library key="library"/></Suspense>}/>
      <Route path="/favorites" element={<Suspense fallback={<h1>Favorites</h1>}><Library key="favorites" favorites/></Suspense>}/>
      <Route path="/history" element={<Suspense fallback={<h1>History</h1>}><History/></Suspense>}/>
      <Route path="/presets" element={<Suspense fallback={<h1>Prompt presets</h1>}><Presets/></Suspense>}/>
      <Route path="/billing" element={<Suspense fallback={<h1>Billing &amp; credits</h1>}><BillingPage/></Suspense>}/>
      <Route path="/settings" element={<Suspense fallback={<h1>Settings</h1>}><AccountPage/></Suspense>}/>
      <Route path="/project/:projectId" element={<Suspense fallback={<h1>Project detail</h1>}><ProjectDetail/></Suspense>} />
    </Route>
    <Route element={<WorkspaceLayout admin />}>
      {adminNavigation.map(item => <Route key={item.to} path={item.to} element={<Suspense fallback={<h1>{item.label}</h1>}><AdminPage key={item.to} route={item.to} title={item.label}/></Suspense>} />)}
    </Route>
  </Routes>
}
