import { adminPreviewLogin,adminPreviewMfa,createAdminPreview } from './admin-mock'
import type { AdminPersona } from './admin-mock'
type Preview=ReturnType<typeof createAdminPreview>
let persona:AdminPersona='COMBINED'
let instance:Promise<Preview>|undefined
export function currentAdminPersona(){return persona}
/** Explicit synthetic preview profile, never a real role assignment or customer session. */
export async function getAdminPreview():Promise<Preview>{
  if(!instance)instance=(async()=>{
    const preview=createAdminPreview(persona)
    const result=await preview.session.login(adminPreviewLogin)
    if(result.status!=='mfa-required')throw Error('Synthetic MFA challenge required')
    const state=await preview.session.verifyMfa(adminPreviewMfa)
    if(state.status!=='authenticated')throw Error('Synthetic preview authentication failed')
    return preview
  })()
  const pending=instance
  try{
    const preview=await pending,state=preview.session.snapshot()
    if(state.status!=='authenticated')throw Error('Preview session unavailable')
    if(Date.parse(state.session.expires_at)<=Date.now()+1000)await preview.session.refresh()
    return preview
  }catch(e){if(instance===pending)instance=undefined;throw e}
}
export async function switchAdminPersona(next:AdminPersona){
  const previous=instance
  persona=next;instance=undefined
  if(previous)await (await previous).session.logout()
}
