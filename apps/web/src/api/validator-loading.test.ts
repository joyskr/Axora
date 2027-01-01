import { describe,expect,it } from 'vitest'
import { operations } from './generated/contract'
import { loadValidator,validatorNames } from './generated/validators.mjs'

describe('lazy frozen validator coverage',()=>{
  it('loads every request, response, event root without dropping or duplicating validation',async()=>{
    const expected=new Set<string>(['schema_JobProgress'])
    for(const meta of Object.values(operations)){
      expected.add(meta.request)
      for(const value of Object.values(meta.responses))if(value!==null)expected.add(value)
    }
    expect(expected.size).toBe(146)
    expect(new Set(validatorNames)).toEqual(expected)
    await Promise.all([...expected].map(async name=>{
      const fn=await loadValidator(name)
      expect(typeof fn,name).toBe('function')
      // No frozen browser request/response/event root permits undefined.
      expect(fn?.(undefined),name).toBe(false)
    }))
  })
  it('does not resolve inherited or unknown names to arbitrary functions',async()=>{
    for(const name of ['__proto__','constructor','toString','not-an-approved-schema'])expect(await loadValidator(name)).toBeUndefined()
  })
})
