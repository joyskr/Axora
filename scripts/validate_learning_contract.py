"""Compose D-101 additive successor from the frozen v1.0.0 and validate it."""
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

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / "contracts/extensions/v1.1.0"
BASE = ROOT / "contracts/baselines/v1.0.0/openapi.bundle.yaml"

def compose():
    manifest = json.loads((EXT / "manifest.json").read_text())
    for name in ("preference.yaml", "access-supplement.yaml"):
        assert hashlib.sha256((EXT / name).read_bytes()).hexdigest() == manifest["files"][name], name
    assert hashlib.sha256(BASE.read_bytes()).hexdigest() == manifest["base_sha256"]
    base = yaml.safe_load(BASE.read_text())
    extension = yaml.safe_load((EXT / "preference.yaml").read_text())
    assert extension["version"] == "1.1.0"
    result = deepcopy(base)
    result["info"]["version"] = extension["version"]
    result["info"]["description"] += " Additive D-101 preference endpoints (disabled until runtime gates pass)."
    for target, additions in ((result["paths"], extension["paths"]),
                              (result["components"]["schemas"], extension["schemas"])):
        assert not target.keys() & additions.keys(), "Extension would modify existing interface"
        target.update(additions)
    unchanged = deepcopy(result)
    unchanged["info"] = base["info"]
    for k in extension["paths"]: del unchanged["paths"][k]
    for k in extension["schemas"]: del unchanged["components"]["schemas"][k]
    assert unchanged == base
    return result, extension

def resolve(node, bundle):
    if isinstance(node, dict):
        if "$ref" in node:
            ref = node["$ref"]
            assert ref.startswith("#/")
            value = bundle
            for part in ref[2:].split("/"):
                value = value[part.replace("~1", "/").replace("~0", "~")]
            return resolve(value, bundle)
        return {k: resolve(v, bundle) for k, v in node.items()}
    if isinstance(node, list): return [resolve(v, bundle) for v in node]
    return node

def validate(bundle, extension):
    OpenAPI.model_validate(bundle)
    existing = yaml.safe_load(BASE.read_text())
    ids = {op["operationId"] for item in existing["paths"].values() for op in item.values()}
    supplement = yaml.safe_load((EXT / "access-supplement.yaml").read_text())
    actual = set()
    for path, item in extension["paths"].items():
        assert path.startswith("/api/v1/organizations/{org_id}/learning/")
        for method, op in item.items():
            oid = op["operationId"]
            assert oid not in ids and oid not in actual
            actual.add(oid)
            assert op["security"] == [{"cookieAuth": []}] and op["x-access-scope"] == "user"
            assert set(re.findall(r"{([^}]+)}", path)) == {p["name"] for p in op["parameters"] if p["in"]=="path" and p["required"]}
            if method != "get":
                assert {"X-CSRF-Token", "Idempotency-Key"} <= {p["name"] for p in op["parameters"] if p["required"]}
            assert {"400","401","403","404","409","422","429","500","503"} <= set(op["responses"])
            resolve(op, bundle)
    assert actual == set(supplement["operations"]) and len(actual)==4
    for schema in extension["schemas"].values(): Draft202012Validator.check_schema(resolve(schema, bundle))
    u = "018f0000-0000-7000-8000-000000000001"
    v = "018f0000-0000-7000-8000-000000000002"
    def test(name, sample, expected):
        validator = Draft202012Validator(resolve(extension["schemas"][name], bundle), format_checker=FormatChecker())
        assert validator.is_valid(sample) == expected, (name,sample)
    test("LearningConsentWrite", {"enabled":True,"notice_version":"1","rights_confirmed":True},True)
    test("LearningConsentWrite", {"enabled":True,"notice_version":"1"},False)
    test("LearningConsentWrite", {"enabled":True,"notice_version":"1","rights_confirmed":False},False)
    test("LearningConsentWrite", {"enabled":False},True)
    test("LearningConsentWrite", {"enabled":False,"rights_confirmed":True},False)
    test("LearningFeedbackWrite", {"job_id":u,"output_no":0,"signal":"REJECTED","reason_code":"MOTION"},True)
    test("LearningFeedbackWrite", {"job_id":u,"output_no":0,"signal":"PREFERRED_PAIR","compared_output_no":1},True)
    test("LearningFeedbackWrite", {"job_id":u,"output_no":0,"signal":"PREFERRED_PAIR"},False)
    test("LearningFeedbackWrite", {"job_id":u,"output_no":0,"signal":"CHOSEN","compared_output_no":1},False)
    test("LearningFeedbackWrite", {"job_id":u,"output_no":0,"signal":"UPSCALE_COMPLETED"},False)
    test("LearningFeedbackWrite", {"job_id":u,"output_no":0,"signal":"REJECTED","prompt":"raw text"},False)
    test("LearningRevisionWrite", {"original_job_id":u,"revised_job_id":v},True)
    test("LearningRevisionWrite", {"original_job_id":u,"revised_job_id":v,"prompt":"raw"},False)
    # Cross-field equality, rights, expiry and authorization are service/DB checks.
    print(f"PASS D-101 additive successor: {len(actual)} operations, {len(extension['schemas'])} schemas; 13 positive/negative payload checks; all v1.0.0 interfaces identical")

def protect(base_ref):
    if not base_ref or base_ref == "0"*40: return
    assert re.fullmatch(r"[0-9a-f]{40}",base_ref)
    relative = EXT.relative_to(ROOT).as_posix()
    paths = subprocess.check_output(["git","-C",str(ROOT),"ls-tree","-r","--name-only",base_ref,"--",relative],text=True).splitlines()
    if paths:
        assert set(paths) == {f"{relative}/{p.name}" for p in EXT.iterdir() if p.is_file()}
        for p in paths:
            assert subprocess.check_output(["git","-C",str(ROOT),"show",f"{base_ref}:{p}"]) == (ROOT/p).read_bytes(), p

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,help="Materialize full v1.1.0 OpenAPI bundle")
    parser.add_argument("--base-ref",default="")
    args = parser.parse_args()
    protect(args.base_ref)
    bundle, extension = compose()
    validate(bundle, extension)
    if args.output: args.output.write_text(yaml.safe_dump(bundle,sort_keys=False))
