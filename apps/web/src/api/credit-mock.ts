import type { Schemas } from './client'
import { fixtureBalance,fixtureId } from './fixtures'
type Lot=Schemas['Allocation']
export type Reservation={allocationId:string;units:number}[]
const DAY=86400000
/** Synthetic allocation ledger; single in-memory writer for generation and dashboard. */
export class CreditMock{
  #lots:Lot[]
  #history:Schemas['CreditMovement'][]=[]
  constructor(private now:()=>number,private nextId:()=>string){
    const issued_at=new Date(now()).toISOString()
    this.#lots=[
      {id:fixtureId(40),kind:'SUBSCRIPTION',funding_class:'PAID',available_units:fixtureBalance.subscription_available_units,reserved_units:0,issued_at,expires_at:new Date(now()+30*DAY).toISOString()},
      {id:fixtureId(41),kind:'PURCHASED',funding_class:'PAID',available_units:fixtureBalance.purchased_available_units,reserved_units:0,issued_at,expires_at:null},
      {id:fixtureId(42),kind:'PROMOTIONAL',funding_class:'PROMOTIONAL',available_units:fixtureBalance.promotional_available_units,reserved_units:0,issued_at,expires_at:new Date(now()+DAY).toISOString()}
    ]
    for(const lot of this.#lots)this.#record(lot,lot.kind==='PURCHASED'?'PURCHASE':'GRANT',lot.available_units,null)
  }
  #record(lot:Lot,kind:string,units:number,job_id:string|null){
    if(units)this.#history.push({id:this.nextId(),allocation_id:lot.id,kind,units,job_id,occurred_at:new Date(this.now()).toISOString()})
  }
  #expired(lot:Lot){return lot.expires_at!==null&&Date.parse(lot.expires_at)<=this.now()}
  #expire(){
    for(const lot of this.#lots)if(this.#expired(lot)&&lot.available_units){
      this.#record(lot,'EXPIRE',lot.available_units,null);lot.available_units=0
    }
  }
  balance():Schemas['Balance']{
    this.#expire()
    const subscription=this.#lots.filter(l=>l.funding_class==='PAID'&&l.kind!=='PURCHASED').reduce((n,l)=>n+l.available_units,0)
    const purchased=this.#lots.filter(l=>l.kind==='PURCHASED').reduce((n,l)=>n+l.available_units,0)
    return {subscription_available_units:subscription,purchased_available_units:purchased,paid_available_units:subscription+purchased,promotional_available_units:this.#lots.filter(l=>l.funding_class==='PROMOTIONAL').reduce((n,l)=>n+l.available_units,0),reserved_units:this.#lots.reduce((n,l)=>n+l.reserved_units,0),frozen_units:0}
  }
  allocations(){this.#expire();return structuredClone(this.#lots)}
  history(){this.#expire();return structuredClone(this.#history).reverse()}
  reserve(funding:Schemas['FundingClass'],units:number,job:string):Reservation|null{
    this.#expire()
    const eligible=this.#lots.filter(l=>l.funding_class===funding&&l.available_units>0)
      .sort((a,b)=>Number(a.kind==='PURCHASED')-Number(b.kind==='PURCHASED')||(a.expires_at?Date.parse(a.expires_at):Infinity)-(b.expires_at?Date.parse(b.expires_at):Infinity))
    if(eligible.reduce((n,l)=>n+l.available_units,0)<units)return null
    let left=units;const allocations:Reservation=[]
    for(const lot of eligible){
      const take=Math.min(left,lot.available_units)
      if(!take)break
      lot.available_units-=take;lot.reserved_units+=take;left-=take
      allocations.push({allocationId:lot.id,units:take});this.#record(lot,'RESERVE',take,job)
    }
    return allocations
  }
  settle(allocations:Reservation,job:string,outcome:'COMPLETED'|'FAILED'|'CANCELLED'){
    this.#expire()
    for(const a of allocations){
      const lot=this.#lots.find(l=>l.id===a.allocationId)!
      lot.reserved_units-=a.units
      if(outcome==='COMPLETED'){this.#record(lot,'SETTLE',a.units,job);continue}
      if(!this.#expired(lot)){
        lot.available_units+=a.units;this.#record(lot,outcome==='FAILED'?'RESTORE':'RELEASE',a.units,job)
      }else if(outcome==='FAILED'){
        this.#record(lot,'EXPIRE',a.units,job)
        const restored:Lot={id:this.nextId(),kind:'COMPENSATION',funding_class:lot.funding_class,available_units:a.units,reserved_units:0,issued_at:new Date(this.now()).toISOString(),expires_at:new Date(this.now()+7*DAY).toISOString()}
        this.#lots.push(restored);this.#record(restored,'RESTORE',a.units,job)
      }else this.#record(lot,'EXPIRE',a.units,job)
    }
  }
}
