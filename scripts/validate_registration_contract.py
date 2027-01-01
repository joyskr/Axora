"""Compose D-104 v1.3.0, preserving all previous interface snapshots."""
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
from validate_learning_contract import resolve
from validate_prompt_assistant_contract import compose as compose_prior, protect as protect_prior

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / 'contracts/extensions/v1.3.0'
PATH = '/api/v1/auth/registration-requests'


def compose():
    manifest = json.loads((EXT / 'manifest.json').read_text())
    assert manifest['version'] == '1.3.0' and manifest['decision'] == 'D-104'
    assert manifest['predecessor_manifest_sha256'] == hashlib.sha256(
        (EXT.parent / 'v1.2.0/manifest.json').read_bytes()).hexdigest()
    assert set(manifest['files']) == {'registration.yaml', 'access-supplement.yaml'}
    for name, digest in manifest['files'].items():
        assert hashlib.sha256((EXT / name).read_bytes()).hexdigest() == digest, name
    prior, _, _ = compose_prior()
    extension = yaml.safe_load((EXT / 'registration.yaml').read_text())
    assert extension['version'] == '1.3.0'
    result = deepcopy(prior)
    result['info']['version'] = '1.3.0'
    result['info']['description'] += ' Additive D-104 verification-first registration.'
    for target, added in ((result['paths'], extension['paths']), (result['components']['schemas'], extension['schemas'])):
        assert not target.keys() & added.keys()
        target.update(added)
    unchanged = deepcopy(result)
    unchanged['info'] = prior['info']
    for k in extension['paths']:
        del unchanged['paths'][k]
    for k in extension['schemas']:
        del unchanged['components']['schemas'][k]
    assert unchanged == prior
    return result, extension, prior


def validate(bundle, extension, prior):
    OpenAPI.model_validate(bundle)
    old_ids = {v['operationId'] for item in prior['paths'].values() for v in item.values()}
    assert len(old_ids) == 143
    assert set(extension['paths']) == {PATH} and set(extension['paths'][PATH]) == {'post'}
    op = extension['paths'][PATH]['post']
    assert op['operationId'] == 'createRegistrationRequest' and op['operationId'] not in old_ids
    assert op['security'] == [] and op['x-access-scope'] == 'none'
    assert op['parameters'][0]['name'] == 'Origin' and op['parameters'][0]['required'] is True
    assert set(op['responses']) == {'202','400','403','422','429','500','503'}
    assert op['responses']['202']['headers'] == {'Cache-Control': {'schema': {'type': 'string', 'const': 'no-store'}}}
    assert op['requestBody']['content']['application/json']['schema'] == {'$ref': '#/components/schemas/Registration'}
    assert bundle['paths']['/api/v1/auth/register'] == prior['paths']['/api/v1/auth/register']
    access = yaml.safe_load((EXT / 'access-supplement.yaml').read_text())
    assert access['version'] == '1.3.0' and set(access['operations']) == {op['operationId']}
    assert set(extension['schemas']) == {'RegistrationRequestAccepted'}
    resolve(op, bundle)
    response = Draft202012Validator(extension['schemas']['RegistrationRequestAccepted'])
    req = Draft202012Validator(resolve(op['requestBody']['content']['application/json']['schema'], bundle), format_checker=FormatChecker())
    good = {'email':'example@example.com','password':'synthetic-password','terms_version':'v1'}
    checks = [(response, {'verification_required': True}, True), (response, {}, False),
              (response, {'verification_required': False}, False),
              (response, {'verification_required': True,'user_id':'fake'}, False),
              (response, {'verification_required': True,'access_token':'fake'}, False),
              (response, {'verification_required': True,'verification_token':'fake'}, False),
              (response, {'verification_required': True,'mfa_required':True}, False),
              (req, good, True), (req, {**good,'password':'short'}, False),
              (req, {**good,'email':'invalid'}, False), (req, {**good,'role':'SUPER_ADMIN'}, False),
              (req, {k:v for k,v in good.items() if k!='terms_version'}, False)]
    for validator, example, expected in checks:
        assert validator.is_valid(example) == expected, example
    print(f'PASS D-104: 1 additive operation, 1 schema, {len(checks)} payload checks; 144 total operations; prior interfaces identical')


def protect(base_ref):
    protect_prior(base_ref)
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
