import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router-dom'
import { PublicLayout, WorkspaceLayout } from './components/Layout'
import { AdminOverview, FoundationPage, Landing, WorkspaceOverview } from './features/pages'
import { adminNavigation, workspaceNavigation } from './lib/navigation'

const Projects = lazy(() => import('./features/workspace/WorkspacePages').then(m=>({default:m.Projects})))
const ProjectDetail = lazy(() => import('./features/workspace/WorkspacePages').then(m=>({default:m.ProjectDetail})))
const Library = lazy(() => import('./features/workspace/WorkspacePages').then(m=>({default:m.Library})))
const History = lazy(() => import('./features/workspace/WorkspacePages').then(m=>({default:m.History})))
const Presets = lazy(() => import('./features/workspace/WorkspacePages').then(m=>({default:m.Presets})))
const BillingPage=lazy(()=>import('./features/billing/BillingPage'))
const AccountPage=lazy(()=>import('./features/billing/AccountPage'))
const ImageStudio = lazy(() => import('./features/studio/ImageStudio'))

export function App() {
  return <Routes>
    <Route element={<PublicLayout />}>
      <Route index element={<Landing />} />
      <Route path="/features" element={<FoundationPage title="Creative tools" description="Image, video and project workflows." />} />
      <Route path="/pricing" element={<FoundationPage title="Plans & credits" description="Commercial amounts and entitlements have not been validated." />} />
      <Route path="/help" element={<FoundationPage title="Help" description="Guidance and policy screens are planned." />} />
      <Route path="/legal" element={<FoundationPage title="Privacy & terms" description="Final commercial legal documents are pending approval." />} />
      <Route path="/login" element={<FoundationPage title="Sign in" description="Real authentication will be implemented in a later phase." />} />
      <Route path="/signup" element={<FoundationPage title="Create account" description="Registration is not connected." />} />
      <Route path="*" element={<FoundationPage title="Page not found" description="The requested route is not available." back="/" />} />
    </Route>
    <Route element={<WorkspaceLayout />}>
      <Route path="/app" element={<WorkspaceOverview />} />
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
      {workspaceNavigation.filter(item => !['/app','/studio/image','/studio/video','/upscale','/projects','/library','/favorites','/history','/presets','/billing','/settings'].includes(item.to)).map(item =>
        <Route key={item.to} path={item.to} element={<FoundationPage title={item.label} description={item.to === '/studio/video' ? 'Video preview and full-quality generation remain mock-only until validation; source video upscale also requires approved capability and contract representation.' : 'Design direction approved; this feature is in development.'} back="/app" />} />)}
      <Route path="/project/:projectId" element={<Suspense fallback={<h1>Project detail</h1>}><ProjectDetail/></Suspense>} />
    </Route>
    <Route element={<WorkspaceLayout admin />}>
      <Route path="/admin" element={<AdminOverview />} />
      {adminNavigation.filter(item => item.to !== '/admin').map(item =>
        <Route key={item.to} path={item.to} element={<FoundationPage title={item.label} description="Design-only administrative route. No real accounts, financial data, GPU controls or privilege grants." back="/admin" />} />)}
    </Route>
  </Routes>
}
