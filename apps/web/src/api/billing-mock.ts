import type { MockRequest,MockResponse,Schemas } from './client'
import { fixtureId,fixtureStorage } from './fixtures'
import type { GenerationMock } from './generation-mock'
type Plan=Schemas['Plan']
type Change=Schemas['SubscriptionChange']
type ChangeQuote=Schemas['SubscriptionChangeQuote']
const DAY=86400000
const plans:Plan[]=[
  {id:fixtureId(50),version_id:fixtureId(51),name:'Demo Basic',allocation_units:1000,allocation_frequency:'MONTHLY',entitlements:{storage_quota_bytes:50000},prices:[{id:fixtureId(52),currency:'INR',amount_minor:10000,interval:'MONTHLY'},{id:fixtureId(53),currency:'INR',amount_minor:120000,interval:'ANNUAL'}]},
  {id:fixtureId(54),version_id:fixtureId(55),name:'Demo Starter',allocation_units:3000,allocation_frequency:'MONTHLY',entitlements:{storage_quota_bytes:fixtureStorage.quota_bytes},prices:[{id:fixtureId(56),currency:'INR',amount_minor:20000,interval:'MONTHLY'},{id:fixtureId(57),currency:'INR',amount_minor:240000,interval:'ANNUAL'}]},
  {id:fixtureId(58),version_id:fixtureId(59),name:'Demo Pro',allocation_units:6000,allocation_frequency:'MONTHLY',entitlements:{storage_quota_bytes:2000000},prices:[{id:fixtureId(60),currency:'INR',amount_minor:40000,interval:'MONTHLY'},{id:fixtureId(61),currency:'INR',amount_minor:480000,interval:'ANNUAL'}]}
]
const packs:Schemas['CreditPack'][]=[{id:fixtureId(62),version_id:fixtureId(63),units:1000,amount_minor:10000,currency:'INR'},{id:fixtureId(64),version_id:fixtureId(65),units:5000,amount_minor:45000,currency:'INR'}]
const current=plans[1]!
export const billingOperations=['listPlans','getSubscription','quoteSubscriptionChange','confirmSubscriptionChange','cancelSubscription','listCreditPacks','listAllocations','listCreditHistory','listPayments','listInvoices','getInvoice','createPurchaseOrder','getPurchaseOrder','startCheckout'] as const
/** All amounts/entitlements are arbitrary fixtures, not commercial offers. No verified payment or activation. */
export class BillingMock{
  #subscription: Schemas['Subscription']
  #begin:number
  #quotes=new Map<string,{quote:ChangeQuote;change:Change}>()
  #used=new Set<string>()
  #scheduled=false
  #orders=new Map<string,Schemas['PaymentOrder']>()
  #attempts=new Map<string,Schemas['Payment']>()
  #replays=new Map<string,{fingerprint:string;response:MockResponse}>()
  constructor(private now:()=>number,private nextId:()=>string,private generation:GenerationMock){
    this.#begin=now()
    this.#subscription={id:fixtureId(66),plan_version_id:current.version_id,status:'ACTIVE',period_end:new Date(now()+30*DAY).toISOString(),auto_renew:true}
  }
  subscription(){return structuredClone(this.#subscription)}
  #storageQuote(target:Plan){
    const {used_bytes,reserved_bytes}=this.generation.storage(),target_quota_bytes=Number(target.entitlements.storage_quota_bytes)
    const excess_bytes=Math.max(0,used_bytes+reserved_bytes-target_quota_bytes)
    return {used_bytes,reserved_bytes,target_quota_bytes,excess_bytes,storage_eligible:excess_bytes===0,storage_blocking_reason:excess_bytes?'STORAGE_QUOTA_EXCEEDED' as const:null}
  }
  handle(request:MockRequest,success:(body?:unknown)=>MockResponse,error:(status:number,code:Schemas['ErrorCode'],message:string)=>MockResponse,page:<T>(items:T[])=>MockResponse):MockResponse{
    const {operation,input}=request
    const idem=input.headers?.['Idempotency-Key'],key=operation+':'+idem,fingerprint=JSON.stringify([input.path,input.body])
    if(idem){const prior=this.#replays.get(key);if(prior)return prior.fingerprint===fingerprint?structuredClone(prior.response):error(409,'IDEMPOTENCY_CONFLICT','Demo key already used')}
    const remember=(body:unknown)=>{const response=success(body);if(idem)this.#replays.set(key,{fingerprint,response:structuredClone(response)});return response}
    const periodEnd=Date.parse(this.#subscription.period_end!)
    // Demo lifecycle stops at the paid boundary; never auto-charge or create credits.
    if(this.now()>=periodEnd&&this.#subscription.status==='ACTIVE'){this.#subscription.status='EXPIRED';this.#subscription.auto_renew=false}
    const refreshOrder=(id:string)=>{
      const order=this.#orders.get(id)
      if(order?.status==='PENDING'&&Date.parse(order.expires_at)<=this.now()){
        order.status='EXPIRED';const attempt=this.#attempts.get(id);if(attempt)attempt.status='EXPIRED'
      }
      return order
    }
    switch(operation){
      case 'listPlans':return page(plans)
      case 'getSubscription':return success(this.#subscription)
      case 'listCreditPacks':return page(packs)
      case 'listAllocations':this.generation.advance();return page(this.generation.credits.allocations())
      case 'listCreditHistory':this.generation.advance();return page(this.generation.credits.history())
      case 'listInvoices':return page([])
      case 'getInvoice':return error(404,'NOT_FOUND','No verified demo invoice')
      case 'listPayments':for(const id of this.#orders.keys())refreshOrder(id);return page([...this.#attempts.values()].reverse())
      case 'cancelSubscription':
        if(this.#subscription.status!=='ACTIVE')return error(409,'STATE_CONFLICT','No active demo period')
        this.#subscription.auto_renew=false;this.#scheduled=false;return remember(this.#subscription)
      case 'quoteSubscriptionChange':{
        if(this.#subscription.status!=='ACTIVE'||!this.#subscription.auto_renew||this.#scheduled)return error(409,'STATE_CONFLICT','No eligible active demo subscription change')
        const change=input.body as Change,target=plans.find(p=>p.version_id===change.target_plan_version_id),price=target?.prices.find(p=>p.id===change.target_price_id)
        if(!target||!price)return error(404,'NOT_FOUND','Demo plan price not found')
        const expected=price.interval!=='MONTHLY'?'INTERVAL_CHANGE':price.amount_minor>current.prices[0]!.amount_minor?'UPGRADE':price.amount_minor<current.prices[0]!.amount_minor?'DOWNGRADE':null
        if(expected!==change.type)return error(422,'VALIDATION_FAILED','Select the matching demo change type')
        const immediate=change.type==='UPGRADE',remaining=Math.max(0,periodEnd-this.now()),cycle=periodEnd-this.#begin
        const quote:ChangeQuote={id:this.nextId(),amount_minor:immediate?Math.ceil((price.amount_minor-current.prices[0]!.amount_minor)*remaining/cycle):0,currency:price.currency,
          extra_credit_units:immediate?Math.floor((target.allocation_units-current.allocation_units)*remaining/cycle):0,effective_at:new Date(immediate?this.now():periodEnd).toISOString(),expires_at:new Date(this.now()+60000).toISOString(),...this.#storageQuote(target)}
        this.#quotes.set(quote.id,{quote,change});return success(quote)
      }
      case 'confirmSubscriptionChange':{
        const id=(input.body as Schemas['ChangeConfirm']).quote_id,item=this.#quotes.get(id)
        if(!item)return error(404,'NOT_FOUND','Demo change quote not found')
        if(this.#used.has(id))return error(409,'QUOTE_USED','Demo change already confirmed')
        if(Date.parse(item.quote.expires_at)<=this.now())return error(409,'QUOTE_EXPIRED','Demo change quote expired')
        if(!this.#subscription.auto_renew||this.#scheduled||this.#subscription.status!=='ACTIVE')return error(409,'STATE_CONFLICT','Demo period changed')
        const target=plans.find(p=>p.version_id===item.change.target_plan_version_id)!
        if(!this.#storageQuote(target).storage_eligible)return error(409,'DOWNGRADE_STORAGE_BLOCKED','Clear excess storage before confirming a lower quota')
        if(item.change.type==='UPGRADE')return error(409,'PAYMENT_UNVERIFIED','Upgrade needs a verified payment; demo cannot activate it')
        this.#used.add(id);this.#scheduled=true;return remember({id:this.nextId(),status:'SCHEDULED'})
      }
      case 'createPurchaseOrder':{
        const body=input.body as Schemas['Purchase'];let amount:number|undefined,currency='INR'
        if(body.kind==='CREDIT_PACK'){
          const pack=packs.find(p=>p.version_id===body.pack_version_id);amount=pack?.amount_minor;currency=pack?.currency??currency
        }else if(body.kind==='CUSTOM_CREDITS'){
          if(!body.credit_units||body.credit_units<1000||body.credit_units>100000||body.credit_units%1000!==0)return error(422,'VALIDATION_FAILED','Demo custom range is 1–100 whole credits')
          amount=body.credit_units*10
        }else if(body.kind==='UPGRADE'){
          const q=this.#quotes.get(body.change_quote_id??'')
          if(!q||q.change.type!=='UPGRADE')return error(422,'VALIDATION_FAILED','An upgrade quote is required')
          if(Date.parse(q.quote.expires_at)<=this.now())return error(409,'QUOTE_EXPIRED','Demo upgrade quote expired')
          if(this.#used.has(q.quote.id))return error(409,'QUOTE_USED','Demo upgrade quote already used')
          if(!this.#subscription.auto_renew||this.#scheduled||this.#subscription.status!=='ACTIVE')return error(409,'STATE_CONFLICT','Demo subscription changed')
          amount=q.quote.amount_minor;currency=q.quote.currency;this.#used.add(q.quote.id)
        }else return error(409,'STATE_CONFLICT','Active demo subscription: use a plan-change quote')
        if(amount===undefined)return error(404,'NOT_FOUND','Demo purchase option not found')
        const order:Schemas['PaymentOrder']={id:this.nextId(),status:'PENDING',amount_minor:amount,currency,expires_at:new Date(this.now()+600000).toISOString()}
        this.#orders.set(order.id,order);return remember(order)
      }
      case 'getPurchaseOrder':{const order=refreshOrder(input.path?.order_id??'');return order?success(order):error(404,'NOT_FOUND','Demo order not found')}
      case 'startCheckout':{
        const order=refreshOrder(input.path?.order_id??'')
        if(!order)return error(404,'NOT_FOUND','Demo order not found')
        if(order.status!=='PENDING')return error(409,'STATE_CONFLICT','Demo order no longer pending')
        let attempt=this.#attempts.get(order.id)
        if(!attempt){attempt={id:this.nextId(),order_id:order.id,status:'PENDING',amount_minor:order.amount_minor,currency:order.currency,created_at:new Date(this.now()).toISOString()};this.#attempts.set(order.id,attempt)}
        return remember({attempt_id:attempt.id,checkout_url:null,provider:'MOCK',provider_parameters:{demo_only:true}})
      }
      default: return error(422,'UNSUPPORTED_PARAMETER','Unsupported demo billing operation')
    }
  }
}
