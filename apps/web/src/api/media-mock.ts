import type { MockRequest, MockResponse, Schemas } from './client'
import { sourceMedia } from './image-fixtures'
import { videoSourceMedia } from './video-fixtures'

type Asset = Schemas['Media']
type Upload = {input: Schemas['UploadInit']; grant: Schemas['UploadGrant']; transferred:boolean; activationAt?:number}
type Fail = (status:number,code:Schemas['ErrorCode'],message:string)=>MockResponse
export const mediaOperations=['startUpload','completeUpload','deleteMedia','downloadMedia'] as const
// Preview timings and MIME/size limits are illustrative, not validated commercial limits.
export const mockMediaPolicy={grantMs:60_000,unusedMs:600_000,quarantineMs:900,cleanupMs:1800,deleteStageMs:600,temporaryMs:86_400_000,savedMs:604_800_000,maxBytes:1_000_000,downloadMs:60_000} as const
const mimeKind:Record<string,'IMAGE'|'VIDEO'>={'image/png':'IMAGE','image/jpeg':'IMAGE','image/webp':'IMAGE','video/mp4':'VIDEO','video/webm':'VIDEO'}
export function mediaMetadata(contentType:string,size:number):Schemas['UploadInit']|null{
  const kind=Object.hasOwn(mimeKind,contentType)?mimeKind[contentType]:undefined
  return kind&&Number.isSafeInteger(size)&&size>0&&size<=mockMediaPolicy.maxBytes?{content_type:contentType,size_bytes:size,kind}:null
}
export function retentionLabel(expiresAt:string|null,now:number){
  if(!expiresAt)return 'No scheduled expiry'
  const seconds=Math.max(0,Math.ceil((Date.parse(expiresAt)-now)/1000))
  if(seconds<=0)return 'Expired · awaiting cleanup'
  const days=Math.floor(seconds/86400),hours=Math.floor(seconds%86400/3600),mins=Math.floor(seconds%3600/60)
  return days?days+'d '+hours+'h remaining':hours?hours+'h '+mins+'m remaining':mins?mins+'m remaining':seconds+'s remaining'
}
const iso=(ms:number)=>new Date(ms).toISOString()
/** Metadata-only registry. No file bytes, real scan, signed URLs, storage credentials or HTTP transfer. */
export class MediaMock {
  readonly records=new Map<string,Asset>([[sourceMedia.id,structuredClone(sourceMedia)],[videoSourceMedia.id,structuredClone(videoSourceMedia)]])
  #samples=new Set([sourceMedia.id,videoSourceMedia.id])
  #uploads=new Map<string,Upload>()
  #pins=new Map<string,Set<string>>()
  #cleanup=new Map<string,number>()
  #occupiedCleanup=new Set<string>()
  #savedPolicyApplied=new Set<string>()
  #replays=new Map<string,{fingerprint:string;response:MockResponse}>()
  constructor(private now:()=>number,private nextId:()=>string){}
  isPinned(id:string){return !!this.#pins.get(id)?.size}
  active(id:string){
    const a=this.records.get(id)
    return a?.status==='ACTIVE'&&(a.expires_at===null||Date.parse(a.expires_at)>this.now())?a:undefined
  }
  get(id:string){
    const a=this.records.get(id)
    if(!a||a.status==='DELETED'||a.status==='EXPIRED'||(a.status==='ACTIVE'&&!this.active(id)))return undefined
    return a
  }
  list(){return [...this.records.values()].filter(a=>this.active(a.id))}
  add(a:Asset){this.records.set(a.id,a)}
  // Bundled samples are not billed until explicitly saved/linked; all accepted real-looking fixture records occupy quota.
  counted(a:Asset,linked:(id:string)=>boolean){return !this.#samples.has(a.id)||a.saved||linked(a.id)||this.#occupiedCleanup.has(a.id)}
  used(linked:(id:string)=>boolean){
    return [...this.records.values()].filter(a=>!['UPLOADING','DELETED'].includes(a.status)&&this.counted(a,linked)).reduce((n,a)=>n+a.size_bytes,0)
  }
  reserved(){return [...this.records.values()].filter(a=>a.status==='UPLOADING').reduce((n,a)=>n+a.size_bytes,0)}
  savePolicy(id:string){
    const a=this.active(id)
    if(!a||a.origin!=='UPLOAD'||this.#samples.has(id)||this.#savedPolicyApplied.has(id))return
    this.#savedPolicyApplied.add(id)
    a.expires_at=iso(Math.max(a.expires_at?Date.parse(a.expires_at):0,this.now()+mockMediaPolicy.savedMs))
  }
  pin(ids:string[],job:string){
    for(const id of new Set(ids)){const pins=this.#pins.get(id)??new Set<string>();pins.add(job);this.#pins.set(id,pins)}
  }
  unpin(ids:string[],job:string,linked:(id:string)=>boolean){
    for(const id of new Set(ids)){
      const pins=this.#pins.get(id);pins?.delete(job)
      if(!pins?.size)this.#pins.delete(id)
      const a=this.records.get(id)
      if(a?.origin==='UPLOAD'&&!this.#samples.has(id)&&a.status==='ACTIVE'&&!a.saved&&!linked(id))
        a.expires_at=iso(Math.max(a.expires_at?Date.parse(a.expires_at):0,this.now()+mockMediaPolicy.temporaryMs))
    }
  }
  #schedule(a:Asset,at:number){a.status='EXPIRED';this.#cleanup.set(a.id,at)}
  advance(linked:(id:string)=>boolean,onDeleted:(id:string)=>void){
    const now=this.now()
    for(const u of this.#uploads.values()){
      const a=this.records.get(u.grant.asset_id)!
      if(a.status==='UPLOADING'&&Date.parse(u.grant.expires_at)<=now){
        // Abandoned grants are reservation-only; release through the same cleanup timeline.
        if(now>=Date.parse(u.grant.expires_at)+mockMediaPolicy.cleanupMs){a.status='DELETED';onDeleted(a.id)}
      }else if(a.status==='QUARANTINED'&&u.activationAt!==undefined&&now>=u.activationAt){
        a.status='ACTIVE';a.expires_at=iso(u.activationAt+mockMediaPolicy.unusedMs)
      }
    }
    for(const a of this.records.values()){
      if(a.status==='ACTIVE'&&a.expires_at&&Date.parse(a.expires_at)<=now&&!this.isPinned(a.id)){
        if(this.counted(a,linked))this.#occupiedCleanup.add(a.id)
        this.#schedule(a,Date.parse(a.expires_at))
      }
      const start=this.#cleanup.get(a.id)
      if(start===undefined||this.isPinned(a.id))continue
      if(now>=start+mockMediaPolicy.cleanupMs){a.status='DELETED';a.saved=false;a.favorite=false;onDeleted(a.id);this.#cleanup.delete(a.id);this.#occupiedCleanup.delete(a.id)}
      else if(a.status==='DELETION_REQUESTED'&&now>=start+mockMediaPolicy.deleteStageMs)a.status='DELETING'
      // Keep physical bytes counted during EXPIRED/DELETING, including linked samples.
    }
  }
  /** Explicit mock equivalent of sending metadata to the exact granted private-object destination. */
  transfer(grant:Schemas['UploadGrant'],metadata:Schemas['UploadInit']){
    const u=this.#uploads.get(grant.upload_id),a=u&&this.records.get(u.grant.asset_id)
    if(!u||!a||a.status!=='UPLOADING'||this.now()>=Date.parse(u.grant.expires_at)||grant.asset_id!==u.grant.asset_id||grant.put_url!==u.grant.put_url||
      JSON.stringify(grant.headers)!==JSON.stringify(u.grant.headers)||metadata.content_type!==u.input.content_type||metadata.size_bytes!==u.input.size_bytes||metadata.kind!==u.input.kind||metadata.checksum!==u.input.checksum)
      throw Error('Synthetic upload grant or metadata rejected')
    u.transferred=true
  }
  handle(request:MockRequest,success:(body?:unknown)=>MockResponse,error:Fail,storage:Schemas['StorageUsage'],linked:(id:string)=>boolean){
    const {operation,input}=request,id=input.path?.asset_id??'',now=this.now()
    const idem=input.headers?.['Idempotency-Key'],key=operation+':'+idem,fingerprint=JSON.stringify([input.path,input.body])
    if(idem){const prior=this.#replays.get(key);if(prior)return prior.fingerprint===fingerprint?structuredClone(prior.response):error(409,'IDEMPOTENCY_CONFLICT','Demo key already used')}
    const remember=(body:unknown)=>{const response=success(body);if(idem)this.#replays.set(key,{fingerprint,response:structuredClone(response)});return response}
    switch(operation){
      case 'startUpload':{
        const body=input.body as Schemas['UploadInit'],checked=mediaMetadata(body.content_type,body.size_bytes)
        if(!checked||checked.kind!==body.kind)return error(422,'VALIDATION_FAILED','Unsupported demo file type or size')
        if(storage.used_bytes+storage.reserved_bytes+body.size_bytes>storage.quota_bytes)return error(409,'STORAGE_QUOTA_EXCEEDED','Demo storage quota exceeded')
        const upload_id=this.nextId(),asset_id=this.nextId()
        const grant={upload_id,asset_id,put_url:'https://upload.axora.invalid/mock/'+upload_id,headers:{'Content-Type':body.content_type},expires_at:iso(now+mockMediaPolicy.grantMs)}
        this.#uploads.set(upload_id,{input:structuredClone(body),grant:structuredClone(grant),transferred:false})
        this.records.set(asset_id,{id:asset_id,kind:body.kind,origin:'UPLOAD',status:'UPLOADING',size_bytes:body.size_bytes,expires_at:grant.expires_at,created_at:iso(now),favorite:false,saved:false})
        return remember(grant)
      }
      case 'completeUpload':{
        const u=this.#uploads.get(input.path?.upload_id??''),a=u&&this.records.get(u.grant.asset_id)
        if(!u||!a)return error(404,'NOT_FOUND','Demo grant unavailable')
        if(a.status!=='UPLOADING'||now>=Date.parse(u.grant.expires_at)||!u.transferred)return error(409,'STATE_CONFLICT','Demo transfer incomplete or grant expired')
        if((input.body as Schemas['UploadComplete']).checksum!==u.input.checksum)return error(422,'VALIDATION_FAILED','Demo checksum mismatch')
        u.activationAt=now+mockMediaPolicy.quarantineMs;a.status='QUARANTINED';a.expires_at=null
        return remember(a)
      }
      case 'deleteMedia':{
        const a=this.active(id)
        if(!a)return error(404,'NOT_FOUND','Active demo media unavailable')
        if(this.isPinned(id))return error(409,'STATE_CONFLICT','Active job depends on this demo media')
        if(this.counted(a,linked))this.#occupiedCleanup.add(id)
        a.status='DELETION_REQUESTED';this.#cleanup.set(id,now)
        return remember({id,status:'DELETION_REQUESTED'})
      }
      case 'downloadMedia':{
        const a=this.active(id)
        if(!a)return error(404,'NOT_FOUND','Active demo media unavailable')
        const expires=Math.min(now+mockMediaPolicy.downloadMs,a.expires_at===null?Infinity:Date.parse(a.expires_at))
        return success({url:'https://download.axora.invalid/mock/'+id+'/'+this.nextId(),expires_at:iso(expires)})
      }
      default:return error(422,'UNSUPPORTED_PARAMETER','Unsupported media preview operation')
    }
  }
}
