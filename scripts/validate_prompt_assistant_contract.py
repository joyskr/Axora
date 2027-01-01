"""Compose and freeze D-103 v1.2.0 without modifying prior contracts."""
from copy import deepcopy
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import yaml
from fastapi.openapi.models import OpenAPI
from jsonschema import Draft202012Validator, FormatChecker
from validate_learning_contract import compose as compose_learning, resolve, protect as protect_learning

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / 'contracts/extensions/v1.2.0'


def compose():
    manifest = json.loads((EXT / 'manifest.json').read_text())
    predecessor = ROOT / 'contracts/extensions/v1.1.0/manifest.json'
    assert manifest['predecessor_manifest_sha256'] == hashlib.sha256(predecessor.read_bytes()).hexdigest()
    assert manifest['version'] == '1.2.0' and manifest['decision'] == 'D-103'
    assert set(manifest['files']) == {'prompt-assistant.yaml', 'access-supplement.yaml'}
    for name, digest in manifest['files'].items():
        assert hashlib.sha256((EXT / name).read_bytes()).hexdigest() == digest, name
    prior, _ = compose_learning()
    extension = yaml.safe_load((EXT / 'prompt-assistant.yaml').read_text())
    assert extension['version'] == '1.2.0'
    result = deepcopy(prior)
    result['info']['version'] = '1.2.0'
    result['info']['description'] += ' Additive D-103 prompt assistant (disabled until runtime gates pass).'
    for target, additions in ((result['paths'], extension['paths']), (result['components']['schemas'], extension['schemas'])):
        assert not target.keys() & additions.keys(), 'Existing interface modified'
        target.update(additions)
    unchanged = deepcopy(result)
    unchanged['info'] = prior['info']
    for key in extension['paths']:
        del unchanged['paths'][key]
    for key in extension['schemas']:
        del unchanged['components']['schemas'][key]
    assert unchanged == prior
    return result, extension, prior


def validate(bundle, extension, prior):
    OpenAPI.model_validate(bundle)
    old_ids = {op['operationId'] for item in prior['paths'].values() for op in item.values()}
    actual = set()
    access = yaml.safe_load((EXT / 'access-supplement.yaml').read_text())
    assert access['version'] == '1.2.0'
    for path, item in extension['paths'].items():
        assert path.startswith(('/api/v1/organizations/{org_id}/prompt-assistant/', '/api/v1/admin/prompt-assistant/'))
        for method, op in item.items():
            oid = op['operationId']
            assert oid not in old_ids and oid not in actual
            actual.add(oid)
            assert op['security'] == [{'cookieAuth': []}]
            assert set(re.findall(r'{([^}]+)}', path)) == {p['name'] for p in op['parameters'] if p['in'] == 'path' and p['required']}
            if path.startswith('/api/v1/admin/'):
                assert op['x-access-scope'] == 'admin' and op['x-requires-mfa'] is True
                assert op['x-required-permission'] == 'technical.flags.manage'
            else:
                assert op['x-access-scope'] == 'user' and 'x-required-permission' not in op
            if method != 'get':
                assert {'X-CSRF-Token', 'Idempotency-Key'} <= {p['name'] for p in op['parameters'] if p['required']}
            assert {'400','401','403','404','409','422','429','500','503'} <= set(op['responses'])
            for code in ('200','202'):
                if code in op['responses']:
                    assert op['responses'][code]['headers']['Cache-Control']['schema']['const'] == 'no-store'
            resolve(op, bundle)
    assert len(actual) == 5 and actual == set(access['operations'])
    assert len(old_ids) == 138 and len(old_ids | actual) == 143
    validators = {}
    for name, schema in extension['schemas'].items():
        resolved = resolve(schema, bundle)
        Draft202012Validator.check_schema(resolved)
        validators[name] = Draft202012Validator(resolved, format_checker=FormatChecker())
    u = '018f0000-0000-7000-8000-000000000001'
    now = '2027-01-01T10:00:00Z'
    later = '2027-01-02T10:00:00Z'
    request = {'idea':'एक सुंदर बगीचा','generation_type':'TEXT_TO_IMAGE','mode':'ENHANCE','notice_version':'1'}
    result = {'english_prompt':'A beautiful garden','negative_prompt':None,'warnings':[]}
    task = {'id':u,'status':'QUEUED','created_at':now,'expires_at':later,'result':None,'error_code':None}
    policy = {'expected_version_id':None,'free_daily_requests':3,'paid_credit_daily_requests':8,'subscriber_daily_requests':20,'max_input_chars':1000,'reason':'test'}
    examples = [
        ('PromptAssistantRequest',request,True),
        ('PromptAssistantRequest',{**request,'idea':'','mode':'TRANSLATE'},False),
        ('PromptAssistantRequest',{**request,'provider':'secret'},False),
        ('PromptAssistantRequest',{**request,'model_version_id':u,'source_language':'hi-IN'},True),
        ('PromptAssistantRequest',{**request,'generation_type':'IMAGE_UPSCALE'},False),
        ('PromptAssistantRequest',{k:v for k,v in request.items() if k!='notice_version'},False),
        ('PromptAssistantRequest',{**request,'idea':'x'*20001},False),
        ('PromptAssistantResult',result,True),
        ('PromptAssistantResult',{**result,'negative_prompt':'bad artifacts'},True),
        ('PromptAssistantTask',task,True),
        ('PromptAssistantTask',{**task,'status':'SUCCEEDED','result':result},True),
        ('PromptAssistantTask',{**task,'status':'SUCCEEDED'},False),
        ('PromptAssistantTask',{**task,'result':result},False),
        ('PromptAssistantTask',{**task,'status':'FAILED','error_code':'TIMEOUT'},True),
        ('PromptAssistantTask',{**task,'status':'FAILED'},False),
        ('PromptAssistantTask',{**task,'status':'FAILED','error_code':'TIMEOUT','result':result},False),
        ('PromptAssistantTask',{**task,'provider_task_id':'opaque'},False),
        ('PromptAssistantPolicyWrite',policy,True),
        ('PromptAssistantPolicyWrite',{**policy,'free_daily_requests':-1},False),
        ('PromptAssistantPolicyWrite',{**policy,'reason':''},False),
        ('PromptAssistantPolicyWrite',{**policy,'max_input_chars':20001},False),
        ('PromptAssistantAvailability',{'available':False,'remaining_requests':0,'window_resets_at':later,'max_input_chars':1000,'notice_version':'1'},True),
    ]
    for name, sample, expected in examples:
        assert validators[name].is_valid(sample) == expected, (name, sample)
    print(f'PASS D-103: {len(actual)} additive operations, {len(validators)} schemas, {len(examples)} payload checks; 143 total operations; prior interfaces identical')


def protect(base_ref):
    protect_learning(base_ref)
    if not base_ref or base_ref == '0'*40:
        return
    assert re.fullmatch(r'[0-9a-f]{40}', base_ref)
    relative = EXT.relative_to(ROOT).as_posix()
    paths = subprocess.check_output(['git','-C',str(ROOT),'ls-tree','-r','--name-only',base_ref,'--',relative],text=True).splitlines()
    if paths:
        assert set(paths) == {f'{relative}/{p.name}' for p in EXT.iterdir() if p.is_file()}
        for path in paths:
            assert subprocess.check_output(['git','-C',str(ROOT),'show',f'{base_ref}:{path}']) == (ROOT/path).read_bytes(), path


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path)
    parser.add_argument('--base-ref', default='')
    args = parser.parse_args()
    protect(args.base_ref)
    bundle, extension, prior = compose()
    validate(bundle, extension, prior)
    if args.output:
        args.output.write_text(yaml.safe_dump(bundle, sort_keys=False, allow_unicode=True))
