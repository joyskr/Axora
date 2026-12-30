"""Offline review checks. Not a substitute for PostgreSQL runtime or deployed conformance tests."""
from pathlib import Path
from copy import deepcopy
from functools import lru_cache
import argparse,json,re
import yaml
from jsonschema import Draft202012Validator, FormatChecker
from fastapi.openapi.models import OpenAPI
R=Path(__file__).resolve().parents[1]; C=R/'contracts'; O=C/'openapi'
@lru_cache(maxsize=None)
def _load(p):return yaml.safe_load(p.read_text())
def load(p):return deepcopy(_load(p))
def ptr(doc, frag):
    node=doc
    if frag:
        for t in frag.removeprefix('/').split('/'):
            node=node[t.replace('~1','/').replace('~0','~')]
    return node
def rewrite_refs(x):
    if isinstance(x,dict):return {k:(v.replace('../openapi.yaml#','#',1) if k=='$ref' and isinstance(v,str) and v.startswith('../openapi.yaml#') else rewrite_refs(v)) for k,v in x.items()}
    if isinstance(x,list):return [rewrite_refs(y) for y in x]
    return x
def deref_local(root_path,ref):
    location,sep,frag=ref.partition('#')
    path=(root_path.parent/location).resolve()
    assert path.is_relative_to(C.resolve()),f'unsafe external ref {ref}'
    return rewrite_refs(ptr(load(path),frag))
def bundle():
    b=load(O/'openapi.yaml')
    b['paths']={k:deref_local(O/'openapi.yaml',v['$ref']) for k,v in b['paths'].items()}
    b['components']['schemas']={k:deref_local(O/'openapi.yaml',v['$ref']) for k,v in b['components']['schemas'].items()}
    return b
def walk_refs(node,b):
    if isinstance(node,dict):
        if '$ref' in node:
            r=node['$ref']; assert r.startswith('#/'),f'unbundled ref {r}';ptr(b,r[1:])
        for v in node.values():walk_refs(v,b)
    elif isinstance(node,list):
        for v in node:walk_refs(v,b)
def inline(schema,b):
    if isinstance(schema,dict):
        if '$ref' in schema:return inline(ptr(b,schema['$ref'][1:]),b)
        return {k:inline(v,b) for k,v in schema.items()}
    if isinstance(schema,list):return [inline(x,b) for x in schema]
    return schema
def positive(schema,example):
    Draft202012Validator(schema,format_checker=FormatChecker()).validate(example)
def negative(schema,example):
    assert not Draft202012Validator(schema,format_checker=FormatChecker()).is_valid(example),f'bad example accepted: {example}'
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--bundle',action='store_true');a=parser.parse_args()
    b=bundle();target=C/'generated/openapi.bundle.yaml'
    if a.bundle:target.write_text(yaml.safe_dump(b,sort_keys=False,allow_unicode=True))
    assert b==load(target),'bundle drift'
    assert b['openapi']=='3.1.0'
    OpenAPI.model_validate(b)
    walk_refs(b,b)
    sc=b['components']['schemas']
    for name,s in sc.items():Draft202012Validator.check_schema(inline(s,b))
    print('PASS modular reference resolution, bundle equality, OpenAPI model and '+str(len(sc))+' JSON Schema syntax checks')
    ops={};admin={}
    for path,methods in b['paths'].items():
        assert path.startswith(('/api/v1/','/internal/v1/'))
        for method,op in methods.items():
            id=op['operationId'];assert id not in ops,id;ops[id]=op
            expected=set(re.findall(r'{([^}]+)}',path))
            actual={p['name'] for p in op.get('parameters',[]) if p['in']=='path' and p['required']}
            assert expected==actual,(path,method,expected,actual)
            assert '409' in op['responses'] and '503' in op['responses']
            if op['x-access-scope']=='admin':
                assert op['x-requires-mfa'] and op['x-required-permission'];admin[op['x-required-permission']]=id
            if path.startswith('/internal/v1/'):assert op['security']==[{'workerAuth':[]}]
            if '/organizations/{org_id}' in path:assert op['x-access-scope']=='user'
    matrix=load(C/'access-matrix.yaml')['platform_permissions'];assert {k:v['operation'] for k,v in matrix.items()}==admin
    print(f'PASS {len(b["paths"])} paths / {len(ops)} unique operation IDs / {len(admin)} admin permission mappings')
    mandatory=['submitGeneration','cancelGeneration','createPurchaseOrder','confirmSubscriptionChange','adminRequestRefund','adminReviewRefund','adminCreditAdjustment','requestDeletion']
    for x in mandatory:assert any(p['name']=='Idempotency-Key' and p['required'] for p in ops[x]['parameters']),x
    for x in ['streamGeneration','getGeneration','workerResult','paymentWebhook','recoverAccount']:assert x in ops
    assert ops['refresh']['security']==[{'refreshCookie':[]}]
    assert 'bearerAuth' not in b['components']['securitySchemes']
    for path,methods in b['paths'].items():
        for method,op in methods.items():
            security=op['security']
            assert {'bearerAuth':[]} not in security
            if method in ('post','put','patch','delete') and security in ([{'cookieAuth':[]}],[{'refreshCookie':[]}]):
                assert any(p['name']=='X-CSRF-Token' and p['required'] for p in op['parameters']),op['operationId']
    for name in ('login','verifyMfa','refresh','recoverAccount'):
        headers=ops[name]['responses']['200']['headers']
        assert all(x in headers['Set-Cookie']['description'] for x in ('axora_access','axora_refresh','axora_csrf','HttpOnly','Secure','host-only'))
        assert headers['Cache-Control']['schema']['const']=='no-store'
    for name in ('logout','logoutAll','requestDeletion','resetPassword','revokeSession'):
        response=next(v for k,v in ops[name]['responses'].items() if k.startswith('2'))
        assert 'Max-Age=0' in response['headers']['Set-Cookie']['description']
    print('PASS required idempotency, cookie-only session/CSRF and worker boundary checks')
    u='018f0000-0000-7000-8000-000000000001'
    gen=inline(sc['GenerationInput'],b)
    base={'generation_type':'TEXT_TO_IMAGE','funding_class':'PROMOTIONAL','selection_mode':'AUTO','output_count':1,'parameters':{}}
    positive(gen,base)
    negative(gen,{**base,'output_count':4})
    positive(gen,{**base,'funding_class':'PAID','output_count':4})
    negative(gen,{**base,'selection_mode':'MANUAL'})
    positive(gen,{**base,'selection_mode':'MANUAL','model_version_id':u})
    negative(gen,{**base,'funding_class':'MIXED'})
    negative(inline(sc['RefundWrite'],b),{'payment_id':u,'amount_minor':100,'reason_code':'CHANGE_OF_MIND','reason':'not eligible'})
    negative(inline(sc['DeletionRequest'],b),{'confirmed':True,'verification_token':'test','immediate':True})
    positive(inline(sc['DeletionRequest'],b),{'confirmed':True,'verification_token':'test'})
    print('PASS representative eligibility/refund/deletion request schema examples')
    when='2026-12-30T12:30:00Z'
    session={'mfa_required':False,'user':{'id':u,'email':'test@example.invalid','display_name':None,'email_verified':True,'status':'ACTIVE'},'organization':{'id':u,'name':'Test','kind':'PERSONAL','role':'OWNER'},'expires_at':when,'refresh_expires_at':when,'csrf_token':'x'*32}
    login=inline(sc['LoginResult'],b)
    positive(login,session)
    positive(login,{'mfa_required':True,'mfa_challenge_id':u})
    negative(login,{'mfa_required':False})
    negative(login,{**session,'refresh_token':'not-allowed'})
    negative(login,{**session,'mfa_required':True,'mfa_challenge_id':u})
    assert ops['refresh']['responses']['200']['content']['application/json']['schema']['$ref'].endswith('/AuthenticatedSession')
    q=inline(sc['SubscriptionChangeQuote'],b)
    quote={'id':u,'amount_minor':0,'currency':'INR','extra_credit_units':0,'effective_at':when,'storage_eligible':False,'expires_at':when,'target_quota_bytes':2_000,'used_bytes':29_000,'reserved_bytes':1_000,'excess_bytes':28_000,'storage_blocking_reason':'STORAGE_QUOTA_EXCEEDED'}
    positive(q,quote)
    negative(q,{**quote,'storage_eligible':True})
    negative(q,{**quote,'excess_bytes':0})
    positive(q,{**quote,'storage_eligible':True,'used_bytes':1000,'reserved_bytes':1000,'excess_bytes':0,'storage_blocking_reason':None})
    wr=inline(sc['WorkerResult'],b)
    out0={'output_no':0,'status':'SUCCEEDED','upload_id':u,'error_code':None,'usage':{}}
    out1={'output_no':1,'status':'FAILED','upload_id':None,'error_code':'MOCK_FAILURE','usage':{}}
    result={'attempt_id':u,'lease_id':u,'fence':1,'usage':{},'outputs':[out0,out1]}
    positive(wr,result)
    negative(wr,{**result,'outputs':[]})
    negative(wr,{**result,'outputs':[out0,out0]})
    negative(wr,{**result,'outputs':[{**out0,'upload_id':None}]})
    negative(wr,{**result,'outputs':[{**out1,'error_code':None}]})
    negative(wr,{**result,'outputs':[{**out1,'upload_id':u}]})
    for k,v in sc.items():
        if k=='ConfigVersion' or k.endswith('ConfigVersion'):
            assert {'published_at','effective_at','version','status'}<=set(v['required']),k
            assert v['allOf'],k
    cfg=inline(sc['ConfigVersion'],b)
    draft={'id':u,'version':1,'status':'DRAFT','effective_at':None,'published_at':None,'definition':{}}
    positive(cfg,draft)
    negative(cfg,{**draft,'status':'PUBLISHED'})
    positive(cfg,{**draft,'status':'PUBLISHED','effective_at':when,'published_at':when})
    print('PASS auth response branches, storage downgrade preview, candidate per-output results and version publication schemas')
    for schema_file,example_file in [('events/event-envelope.v1.schema.json','events/example.job-queued.json'),('jobs/worker-job.v1.schema.json','jobs/example.worker-job.json')]:
        schema=json.loads((C/schema_file).read_text());example=json.loads((C/example_file).read_text())
        Draft202012Validator.check_schema(schema);positive(schema,example)
        if schema_file.startswith('events'):negative(schema,{**example,'schema_version':2})
        else:
            negative(schema,{**example,'fence':0})
            negative(schema,{**example,'output_numbers':[]})
            negative(schema,{**example,'output_numbers':[0,0]})
            assert schema['properties']['output_numbers']==sc['JobSpec']['properties']['output_numbers']
    print('PASS event/worker job JSON Schema examples')
    trace=(C/'TRACEABILITY.md').read_text()
    rows=re.findall(r'^\| ((?:IMG|VID|WRK|ACC|ADM)-\d\d) \| (.+?) \|$',trace,re.M)
    assert len(rows)==37 and len({k for k,v in rows})==37
    for feature,names in rows:
        for n in names.split(', '):assert n in ops,(feature,n)
    print('PASS all 37 feature traceability rows reference defined operations')
    sql=(R/'docs/database/schema.sql').read_text()
    tables=set(re.findall(r'^CREATE TABLE ([a-z_]+\.[a-z_]+)\s*\(',sql,re.M))
    refs=set(re.findall(r'\bREFERENCES ([a-z_]+\.[a-z_]+)\(',sql))
    assert refs<=tables,refs-tables
    for sch,typ in [('jobs.generation_jobs','JobStatus'),('jobs.generation_attempts','AttemptStatus'),('commerce.payment_attempts','PaymentStatus'),('commerce.subscriptions','SubscriptionStatus'),('ops.deletion_requests','DeletionStatus'),('assets.media_assets','MediaStatus')]:
        block=sql.split('CREATE TABLE '+sch+' (',1)[1].split('\n);',1)[0]
        m=re.search(r"status text NOT NULL CHECK\(status IN \(([^)]*)\)\)",block)
        assert m,(sch,typ)
        vals=set(re.findall(r"'([^']+)'",m.group(1)))
        assert vals==set(sc[typ]['enum']),(sch,vals,set(sc[typ]['enum']))
    versions=['commerce.plan_versions','commerce.credit_pack_versions','commerce.promotional_campaigns','commerce.tax_rules','catalog.model_versions','catalog.pricing_rule_versions','assets.retention_policies','compute.gpu_provider_versions','compute.gpu_budget_policy_versions','ops.moderation_policies']
    for table in versions:
        block=sql.split('CREATE TABLE '+table+' (',1)[1].split('\n);',1)[0]
        assert all(k in block for k in ['DRAFT','PUBLISHED','ARCHIVED','effective_at','published_at']),table
        assert 'ON '+table+' FOR EACH ROW EXECUTE FUNCTION ops.guard_version()' in sql,table
    assert 'jobs.attempt_outputs' in tables
    print(f'PASS static DDL table references ({len(tables)} tables), 10 publication guards and six status enum alignments')
    print('LIMITATIONS: DDL not executed against PostgreSQL; OpenAPI model/reference checks are not full external lint or runtime compatibility tests; no application, performance, commercial or security validation.')
if __name__=='__main__':main()
