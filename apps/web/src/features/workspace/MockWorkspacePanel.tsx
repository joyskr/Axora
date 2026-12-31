import { useRef, useState } from 'react'
import type { FailureNotice, Schemas } from '../../api/client'
import type { createMockApi } from '../../api/mock'

type Snapshot = {
  organization: Schemas['Organization']
  balance: Schemas['Balance']
  storage: Schemas['StorageUsage']
  models: Schemas['Model'][]
  jobCount: number
  projectCount: number
  libraryCount: number
}
type View = { status: 'idle' | 'loading' }
  | { status: 'ready'; data: Snapshot }
  | { status: 'error'; notice: FailureNotice }

function displayCredits(units: number): string {
  // Server integer units: 1 credit = 1,000. Display only; never compute deductions.
  return new Intl.NumberFormat('en-IN', { maximumFractionDigits: 3 }).format(units / 1000)
}

export function MockWorkspacePanel() {
  const [view, setView] = useState<View>({ status: 'idle' })
  const mock = useRef<ReturnType<typeof createMockApi> | null>(null)
  const busy = useRef(false)
  async function load() {
    if (busy.current) return
    busy.current = true
    setView({ status: 'loading' })
    try {
      // Load validators only when the user requests the development fixture.
      const { createMockApi, demoLogin } = await import('../../api/mock')
      mock.current = createMockApi()
      const { api, session } = mock.current
      const auth = await session.login(demoLogin)
      if (auth.status !== 'authenticated') throw new Error('Demo workspace session unavailable')
      const path = { org_id: auth.session.organization.id }
      const [organization, balance, storage, models, jobs, projects, library] = await Promise.all([
        api.call('getOrganization', { path }), api.call('getCreditBalance', { path }),
        api.call('getStorageUsage', { path }), api.call('listModels', { path }),
        api.call('listGenerations', { path }), api.call('listProjects', { path }), api.call('listLibrary', { path })
      ])
      setView({ status: 'ready', data: { organization, balance, storage, models: models.items, jobCount: jobs.items.length, projectCount: projects.items.length, libraryCount: library.items.length } })
    } catch (error) {
      mock.current = null
      try {
        const { failureNotice } = await import('../../api/client')
        setView({ status: 'error', notice: failureNotice(error) })
      } catch {
        setView({ status: 'error', notice: { kind: 'unavailable', message: 'Demo adapter could not load. Please retry.' } })
      }
    } finally { busy.current = false }
  }
  async function clear() {
    if (busy.current) return
    busy.current = true
    setView({ status: 'loading' })
    try {
      await mock.current?.session.logout()
      mock.current = null
      setView({ status: 'idle' })
    } catch (error) {
      mock.current = null
      const { failureNotice } = await import('../../api/client')
      setView({ status: 'error', notice: failureNotice(error) })
    } finally { busy.current = false }
  }

  return <section className="panel mock-workspace" aria-labelledby="demo-workspace-title" aria-busy={view.status === 'loading'}>
    <h2 id="demo-workspace-title">Demo workspace data</h2>
    <p>Test the approved API contract with synthetic data. No real account, credits, files or GPU activity.</p>
    {view.status === 'ready' ? <>
      <div role="status" className="mock-status">Loaded {view.data.organization.name} from the mock adapter.</div>
      <dl className="mock-metrics">
        <div><dt>Sample paid credits</dt><dd>{displayCredits(view.data.balance.paid_available_units)}</dd></div>
        <div><dt>Sample promotional credits</dt><dd>{displayCredits(view.data.balance.promotional_available_units)}</dd></div>
        <div><dt>Sample storage used</dt><dd>{view.data.storage.used_bytes.toLocaleString('en-IN')} B</dd></div>
      </dl>
      <h3>Fixture model catalog</h3>
      <ul className="mock-model-list">{view.data.models.map(model =>
        <li key={model.version_id}><span>{model.name}</span><span>{model.available ? 'Demo available' : 'Unavailable'}</span></li>)}</ul>
      <p>{view.data.jobCount} jobs · {view.data.projectCount} projects · {view.data.libraryCount} library items. No real generation is connected.</p>
      <button className="secondary" type="button" onClick={() => void clear()}>Clear demo session</button>
    </> : <>
      {view.status === 'loading' && <p role="status">Loading mock data…</p>}
      {view.status === 'error' && <p role="alert">{view.notice.message}{view.notice.requestId && <span className="mock-request-id"> Request ID: {view.notice.requestId}</span>}</p>}
      <button className="primary" type="button" disabled={view.status === 'loading'} onClick={() => void load()}>{view.status === 'error' ? 'Retry demo data' : 'Load demo data'}</button>
    </>}
  </section>
}
