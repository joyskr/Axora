import {describe,expect,it} from 'vitest'
import {accessOptions,filterHelp,helpTopics} from './content'

describe('approved public preview content',()=>{
  it('shows the three distinct funding options, with no fixed public rates',()=>{
    expect(accessOptions.map(x=>x.name)).toEqual(['Promotional access','Subscription','Independent credits'])
    expect(accessOptions[0].features).toContain('One output per promotional generation')
    expect(accessOptions[0].features).toContain('24-hour generated-media retention on Free')
    expect(accessOptions[2].features).toContain('Mix with available subscription credits')
    expect(JSON.stringify(accessOptions)).not.toMatch(/₹|\$|amount_minor/)
  })
  it('filters help by words, case and category',()=>{
    expect(filterHelp('','All')).toEqual(helpTopics)
    expect(filterHelp('  PROMOTIONAL purchased  ','Credits & billing')).toHaveLength(1)
    expect(filterHelp('promotional purchased','Creative studio')).toEqual([])
    expect(filterHelp('unknown topic','All')).toEqual([])
  })
  it('distinguishes current video gate, credit restoration and mandatory refund exceptions',()=>{
    expect(filterHelp('upscale','Creative studio')[0]?.answer).toContain('approved API successor')
    expect(filterHelp('seven-day','Credits & billing')[0]?.answer).toContain('original funding class')
    expect(filterHelp('monetary refund','Credits & billing').some(x=>x.answer.includes('Mandatory exceptions'))).toBe(true)
    expect(filterHelp('account deletion','Media & account')[0]?.answer).toContain('30-day')
  })
})
