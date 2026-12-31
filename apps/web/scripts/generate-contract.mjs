// Derive browser-only types, route metadata and CSP-compatible validators from the approved frozen spec.
import { createHash } from 'node:crypto'
import { readFileSync, mkdirSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { parse } from 'yaml'
import Ajv2020 from 'ajv/dist/2020.js'
import addFormats from 'ajv-formats'
import standalone from 'ajv/dist/standalone/index.js'

const baseline = new URL('../../../contracts/baselines/v1.0.0/', import.meta.url)
const output = new URL('../src/api/generated/', import.meta.url)
const raw = readFileSync(new URL('openapi.bundle.yaml', baseline))
const manifest = JSON.parse(readFileSync(new URL('manifest.json', baseline), 'utf8'))
const digest = createHash('sha256').update(raw).digest('hex')
if (manifest.version !== '1.0.0' || digest !== manifest.files['openapi.bundle.yaml'].sha256) throw new Error('Frozen contract hash mismatch')
const document = parse(raw.toString('utf8'))
if (document.info.version !== '1.0.0' || !document.openapi.startsWith('3.1.')) throw new Error('Unexpected contract version')
const components = document.components.schemas
const methods = ['get', 'post', 'put', 'patch', 'delete']
const metadata = {}
const requestTypes = {}
const responseTypes = {}
const schemas = new Map()
const exported = {}
const identicalValidators = new Map()
const identifiers = new Set()
const id = name => 'urn:axora:api:v1:' + name
const q = JSON.stringify
const validIdentifier = name => {
  if (!/^[A-Za-z_$][\w$]*$/.test(name)) throw new Error('Invalid identifier: ' + name)
  return name
}
function reference(name) {
  validIdentifier(name)
  if (!components[name]) throw new Error('Unresolved component ' + name)
  const key = 'schema_' + name
  if (!schemas.has(key)) {
    schemas.set(key, null) // permit recursive references without unbounded traversal
    schemas.set(key, rewriteRefs(components[name]))
  }
  return key
}
function componentName(ref) {
  const match = /^#\/components\/schemas\/([A-Za-z_$][\w$]*)$/.exec(ref)
  if (!match) throw new Error('Unsupported schema ref ' + ref)
  return match[1]
}
function rewriteRefs(value) {
  if (Array.isArray(value)) return value.map(rewriteRefs)
  if (!value || typeof value !== 'object') return value
  return Object.fromEntries(Object.entries(value).map(([key, v]) =>
    [key, key === '$ref' ? id(reference(componentName(v))) : rewriteRefs(v)]))
}
// TypeScript cannot express conditional rules, UUID/length/format constraints, or additional
// properties on some unions. Those constraints are always enforced by the generated validators.
const recognized = new Set(['$ref','type','properties','required','additionalProperties','items','oneOf','anyOf','allOf','if','then','else','const','enum','format','pattern','minimum','maximum','minLength','maxLength','minItems','maxItems','uniqueItems','description','default','example'])
function toType(schema) {
  if (schema === true) return 'unknown'
  if (schema === false) return 'never'
  for (const key of Object.keys(schema)) if (!recognized.has(key)) throw new Error('Unsupported schema keyword ' + key)
  if (schema.$ref) { const name = componentName(schema.$ref); reference(name); return 'Schemas[' + q(name) + ']' }
  if ('const' in schema) return q(schema.const)
  if (schema.enum) return schema.enum.map(q).join(' | ')
  if (schema.oneOf || schema.anyOf) return '(' + (schema.oneOf || schema.anyOf).map(toType).join(' | ') + ')'
  let base
  switch (schema.type) {
    case 'object': {
      const properties = Object.entries(schema.properties || {}).map(([key, value]) =>
        q(key) + (schema.required?.includes(key) ? '' : '?') + ': ' + toType(value) + ';')
      if (schema.additionalProperties !== false) properties.push('[key: string]: unknown;')
      base = '{ ' + properties.join(' ') + ' }'; break
    }
    case 'array': base = 'Array<' + toType(schema.items || true) + '>'; break
    case 'integer': case 'number': base = 'number'; break
    case 'string': case 'boolean': case 'null': base = schema.type; break
    case undefined: base = 'unknown'; break
    default: throw new Error('Unsupported JSON schema type ' + schema.type)
  }
  const plain = (schema.allOf || []).filter(v => !('if' in v))
  return plain.length ? '(' + [base, ...plain.map(toType)].join(' & ') + ')' : base
}
function addValidator(name, schema) {
  validIdentifier(name)
  if (schema.$ref && Object.keys(schema).length === 1) {
    const key = reference(componentName(schema.$ref))
    exported[key] = id(key)
    return key
  }
  if (schemas.has(name)) throw new Error('Duplicate validator ' + name)
  const fingerprint = JSON.stringify(schema)
  if (identicalValidators.has(fingerprint)) return identicalValidators.get(fingerprint)
  identicalValidators.set(fingerprint, name)
  schemas.set(name, rewriteRefs(schema))
  exported[name] = id(name)
  return name
}
function objectSchema(properties, required = []) {
  return { type: 'object', additionalProperties: false, properties, ...(required.length ? { required } : {}) }
}

for (const [path, item] of Object.entries(document.paths)) {
  if (!path.startsWith('/api/v1/') || path.startsWith('/api/v1/webhooks/')) continue
  for (const method of methods) {
    const operation = item[method]
    if (!operation) continue
    const name = validIdentifier(operation.operationId)
    if (identifiers.has(name)) throw new Error('Duplicate operation ' + name)
    identifiers.add(name)
    const security = operation.security ?? document.security
    const auth = security.length === 0 ? 'none' : Object.keys(security[0])[0]
    if (!['none','cookieAuth','refreshCookie'].includes(auth) || security.length > 1) throw new Error('Unexpected browser security')
    const all = {}, client = {}, required = [], clientRequired = []
    let csrf = false
    for (const [location, group] of [['path','path'],['query','query'],['header','headers']]) {
      const params = [...(item.parameters || []), ...(operation.parameters || [])].filter(p => p.in === location)
      if (!params.length) continue
      const schemasFor = ps => objectSchema(Object.fromEntries(ps.map(p => [p.name, p.schema])), ps.filter(p => p.required).map(p => p.name))
      all[group] = schemasFor(params)
      if (params.some(p => p.required)) required.push(group)
      const filtered = params.filter(p => {
        if (location === 'header' && p.name === 'X-CSRF-Token') { csrf = true; return false }
        return true
      })
      if (filtered.length) {
        client[group] = schemasFor(filtered)
        if (filtered.some(p => p.required)) clientRequired.push(group)
      }
    }
    if (operation.requestBody) {
      const body = operation.requestBody.content['application/json']?.schema
      if (!body) throw new Error('Non-JSON browser request: ' + name)
      all.body = client.body = body
      if (operation.requestBody.required) { required.push('body'); clientRequired.push('body') }
    }
    requestTypes[name] = toType(objectSchema(client, clientRequired))
    const request = addValidator('request_' + name, objectSchema(all, required))
    const responseValidators = {}
    let success = null
    for (const [status, value] of Object.entries(operation.responses)) {
      let response = value
      if (value.$ref) {
        const match = /^#\/components\/responses\/([A-Za-z0-9_]+)$/.exec(value.$ref)
        response = match && document.components.responses[match[1]]
        if (!response || response.$ref) throw new Error('Unresolved response ' + value.$ref)
      }
      const content = response.content || {}
      const body = content['application/json']?.schema ?? content['text/event-stream']?.schema
      if (Object.keys(content).length && !body) throw new Error('Unsupported response: ' + name)
      if (status.startsWith('2')) {
        if (success !== null) throw new Error('Multiple success shapes: ' + name)
        success = Number(status)
        responseTypes[name] = body ? toType(body) : 'undefined'
      }
      if (!status.startsWith('2') && body?.$ref !== '#/components/schemas/Error') throw new Error('Unexpected error response ' + name + ':' + status)
      responseValidators[status] = body ? addValidator('response_' + name + '_' + status, body) : null
    }
    if (success === null) throw new Error('Missing success: ' + name)
    metadata[name] = { method: method.toUpperCase(), path, auth, csrf, request, success, responses: responseValidators }
  }
}
// The allowlist is sourced from the frozen path table, not a hand-maintained URL list.
if (identifiers.size !== 126) throw new Error('Expected frozen 126 browser operations')
reference('Error')
reference('JobProgress')
exported.schema_JobProgress = id('schema_JobProgress')
const namedTypes = {}
for (const key of schemas.keys()) {
  if (key.startsWith('schema_')) namedTypes[key.slice(7)] = toType(components[key.slice(7)])
}
const typeInterface = (name, items) => 'export interface ' + name + ' {\n' + Object.entries(items).map(([key, value]) => '  ' + q(key) + ': ' + value + ';').join('\n') + '\n}\n'
const types = '// Generated from frozen v1.0.0. Do not edit. SHA256: ' + digest + '\n' +
  typeInterface('Schemas', namedTypes) + typeInterface('OperationRequests', requestTypes) +
  typeInterface('OperationResponses', responseTypes) + 'export type BrowserOperation = keyof OperationRequests\n' +
  'export const operations = ' + JSON.stringify(metadata, null, 2) + ' as const\n'

const ajv = new Ajv2020({ code: { source: true, esm: true }, strict: false, validateFormats: true })
addFormats(ajv)
for (const [name, schema] of schemas) ajv.addSchema({ $id: id(name), ...schema })
let validators = standalone(ajv, exported)
// Ajv's standalone output uses a few CommonJS runtime imports even in ESM mode.
// Replace only the static, approved library imports so the result works in Vite and strict CSP.
const imports = new Map()
validators = validators.replace(/require\("([^"]+)"\)(\.default)?/g, (_, module, suffix) => {
  if (!/^ajv(?:-formats)?\/dist\/(?:formats|runtime\/[a-zA-Z0-9_-]+)$/.test(module)) throw new Error('Unexpected standalone import ' + module)
  const runtimeHelper = module.startsWith('ajv/dist/runtime/')
  if (runtimeHelper !== Boolean(suffix)) throw new Error('Unexpected standalone import shape ' + module)
  if (!imports.has(module)) imports.set(module, 'runtime' + imports.size)
  return imports.get(module)
})
if (/\brequire\s*\(|\beval\s*\(|new Function\s*\(/.test(validators)) throw new Error('Non-CSP standalone output')
const exportsList = Object.keys(exported)
validators = [...imports].map(([module, alias]) => {
  const imported = alias + 'Module'
  const expression = module.startsWith('ajv/dist/runtime/')
    ? 'typeof ' + imported + '.default === "function" ? ' + imported + '.default : ' + imported + '.default.default'
    : imported + '.fullFormats ? ' + imported + ' : ' + imported + '.default'
  return 'import * as ' + imported + ' from ' + q(module + '.js') + ';\nconst ' + alias + ' = ' + expression + ';\n'
}).join('') +
  validators + '\nexport const validators = { ' + exportsList.join(', ') + ' };\n'
mkdirSync(fileURLToPath(output), { recursive: true })
writeFileSync(new URL('contract.ts', output), types)
writeFileSync(new URL('validators.mjs', output), validators)
writeFileSync(new URL('validators.d.mts', output), 'export const validators: Readonly<Record<string, (input: unknown) => boolean | undefined>>\n')
console.log('Generated ' + identifiers.size + ' browser operations, ' + Object.keys(namedTypes).length + ' reachable schemas, ' + exportsList.length + ' standalone validators from ' + digest)
