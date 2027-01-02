import { Route, Routes, Navigate } from 'react-router-dom'
import { PublicLayout, WorkspaceLayout } from '../../components/Layout'
import { LiveAuth, LiveGuard, LiveAccount, LiveAdmin } from './LiveAuth'

export default function LiveRoutes() {
  return <Routes>
    <Route element={<PublicLayout />}>
      <Route index element={<Navigate to="/login" replace />} />
      {['/login','/signup','/forgot-password','/reset-password','/verify-email','/resend-verification'].map(path => <Route key={path} path={path} element={<LiveAuth key={path} />} />)}
      <Route path="/legal" element={<section className="public-page"><h1>Integration test only</h1><p>Commercial terms and privacy policies are not active.</p></section>} />
    </Route>
    <Route element={<LiveGuard />}>
      <Route element={<WorkspaceLayout />}>
        <Route path="/app" element={<LiveAccount />} />
        <Route path="/settings" element={<LiveAccount />} />
        <Route path="*" element={<section className="panel"><h1>Not connected yet</h1><p>This module has no live integration in this build.</p></section>} />
      </Route>
      <Route element={<WorkspaceLayout admin />}>
        {['/admin','/admin/users','/admin/access'].map(path => <Route key={path} path={path} element={<LiveAdmin />} />)}
      </Route>
    </Route>
  </Routes>
}
