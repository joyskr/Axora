// Shared only for the lifetime of this SPA. No browser storage or actual credentials.
import { createMockApi, demoLogin } from './mock'
type Workspace = ReturnType<typeof createMockApi> & { org: string }
let instance: Promise<Workspace> | undefined
export async function getDemoWorkspace(): Promise<Workspace> {
  if (!instance) {
    instance = (async()=>{
      const client=createMockApi(),auth=await client.session.login(demoLogin)
      if(auth.status!=='authenticated')throw Error('Demo workspace unavailable')
      return {...client,org:auth.session.organization.id}
    })()
  }
  const current=instance
  try {
    const workspace=await current
    const state=workspace.session.snapshot()
    if(state.status!=='authenticated')throw Error('Demo session ended; retry')
    if(Date.parse(state.session.expires_at)<=Date.now()+1000)await workspace.session.refresh()
    return workspace
  } catch(error) { if(instance===current)instance=undefined;throw error }
}
export async function clearDemoWorkspace() {
  const old=instance
  instance=undefined
  if(old)await (await old).session.logout()
}
