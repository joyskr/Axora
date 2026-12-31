import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router-dom'
import { PublicLayout, WorkspaceLayout } from './components/Layout'
import { AdminOverview, FoundationPage, Landing, WorkspaceOverview } from './features/pages'
import { adminNavigation, workspaceNavigation } from './lib/navigation'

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
      {workspaceNavigation.filter(item => !['/app','/studio/image','/studio/video','/upscale'].includes(item.to)).map(item =>
        <Route key={item.to} path={item.to} element={<FoundationPage title={item.label} description={item.to === '/studio/video' ? 'Video preview and full-quality generation remain mock-only until validation; source video upscale also requires approved capability and contract representation.' : 'Design direction approved; this feature is in development.'} back="/app" />} />)}
      <Route path="/project/:projectId" element={<FoundationPage title="Project detail" description="Project data is not available until the mock contract adapter is implemented." back="/projects" />} />
    </Route>
    <Route element={<WorkspaceLayout admin />}>
      <Route path="/admin" element={<AdminOverview />} />
      {adminNavigation.filter(item => item.to !== '/admin').map(item =>
        <Route key={item.to} path={item.to} element={<FoundationPage title={item.label} description="Design-only administrative route. No real accounts, financial data, GPU controls or privilege grants." back="/admin" />} />)}
    </Route>
  </Routes>
}
