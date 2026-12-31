// Local build guardrail for frontend payload, not a real-user latency benchmark.
import { readdirSync, statSync } from 'node:fs'
const folder = new URL('../dist/assets/', import.meta.url)
const chunks = readdirSync(folder).filter(name => name.endsWith('.js'))
if (!chunks.length) throw Error('Build must emit JavaScript chunks')
const largest = chunks.map(name => [name,statSync(new URL(name,folder)).size]).sort((a,b)=>b[1]-a[1])[0]
if (largest[1] >= 500_000) throw Error('Oversized JS chunk: '+largest.join(' '))
console.log('PASS JavaScript chunk budget: largest '+largest[0]+' '+largest[1]+' bytes (<500000)')
