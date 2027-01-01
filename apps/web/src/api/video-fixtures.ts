import type { Schemas } from './client'
import { fixtureId } from './fixture-id'

export const videoSizes = [
  { name:'Landscape · 480p preview', tier:'preview', ratio:'16:9',width:854,height:480 },
  { name:'Portrait · 480p preview', tier:'preview',ratio:'9:16',width:480,height:854 },
  { name:'Landscape · 720p',tier:'full',ratio:'16:9',width:1280,height:720 },
  { name:'Portrait · 720p',tier:'full',ratio:'9:16',width:720,height:1280 },
  { name:'Landscape · 1080p',tier:'full',ratio:'16:9',width:1920,height:1080 },
  { name:'Portrait · 1080p',tier:'full',ratio:'9:16',width:1080,height:1920 },
] as const
export const videoDurations = [3000,5000,8000] as const
export const videoParameters = {
  type:'object', additionalProperties:false, properties:{
    seed:{type:'integer',minimum:0,maximum:2147483647},
    steps:{type:'integer',minimum:10,maximum:40,default:20},
    camera_movement:{type:'string',enum:['static','pan_left','pan_right','dolly_in','dolly_out','orbit'],default:'static'}
  }
}
export const isVideoType = (t: Schemas['GenerationType']) => ['TEXT_TO_VIDEO','IMAGE_TO_VIDEO','VIDEO_TO_VIDEO'].includes(t)
export const videoSourceId = fixtureId(21)
export const videoSourceMedia: Schemas['Media'] = {
  id:videoSourceId,kind:'VIDEO',origin:'UPLOAD',status:'ACTIVE',size_bytes:100000,expires_at:null,
  created_at:'2026-12-31T00:00:00Z',favorite:false,saved:false
}
