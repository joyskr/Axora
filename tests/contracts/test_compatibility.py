"""Regression tests for the intentionally conservative v1 freeze."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from check_contract_compatibility import FROZEN, SOURCES, assert_same_contract, check, git


class CompatibilityTests(unittest.TestCase):
    def test_current_baseline(self):
        check(ROOT)

    def test_openapi_semantic_changes(self):
        name = "openapi.bundle.yaml"
        original = (ROOT / FROZEN / name).read_bytes()
        parsed = yaml.safe_load(original)
        assert_same_contract(original, yaml.safe_dump(parsed).encode(), name)
        cases = []
        changed = copy.deepcopy(parsed)
        del changed["paths"]["/api/v1/auth/login"]
        cases.append(changed)
        changed = copy.deepcopy(parsed)
        changed["components"]["securitySchemes"]["cookieAuth"]["name"] = "changed_cookie"
        cases.append(changed)
        changed = copy.deepcopy(parsed)
        changed["components"]["schemas"]["JobStatus"]["enum"].pop()
        cases.append(changed)
        changed = copy.deepcopy(parsed)
        changed["components"]["schemas"]["AuthenticatedSession"]["required"].pop()
        cases.append(changed)
        changed = copy.deepcopy(parsed)
        changed["paths"]["/api/v1/new-unapproved-route"] = {}
        cases.append(changed)
        for candidate in cases:
            with self.subTest(candidate=cases.index(candidate)), self.assertRaises(ValueError):
                assert_same_contract(original, yaml.safe_dump(candidate).encode(), name)

    def test_event_worker_and_rbac_changes(self):
        for filename in ("event-envelope.v1.schema.json", "worker-job.v1.schema.json", "access-matrix.yaml"):
            with self.subTest(filename=filename):
                raw = (ROOT / FROZEN / filename).read_bytes()
                changed = yaml.safe_load(raw)
                changed["unapproved_change"] = True
                encoded = (json.dumps(changed) if filename.endswith(".json") else yaml.safe_dump(changed)).encode()
                with self.assertRaises(ValueError):
                    assert_same_contract(raw, encoded, filename)

    def test_snapshot_rewrite_detected_even_with_updated_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for filename, source in SOURCES.items():
                target = root / "contracts" / source
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / "contracts" / source, target)
            shutil.copytree(ROOT / FROZEN, root / FROZEN)
            git(root, "init", "-q")
            git(root, "add", ".")
            git(root, "-c", "user.name=CI Test", "-c", "user.email=ci@example.invalid", "commit", "-qm", "fixture baseline")
            base_ref = git(root, "rev-parse", "HEAD").decode().strip()
            check(root, base_ref)
            name = "worker-job.v1.schema.json"
            new_data = json.loads((root / FROZEN / name).read_text())
            new_data["description"] = "rewritten baseline"
            raw = json.dumps(new_data).encode()
            (root / FROZEN / name).write_bytes(raw)
            (root / "contracts" / SOURCES[name]).write_bytes(raw)
            mpath = root / FROZEN / "manifest.json"
            manifest = json.loads(mpath.read_text())
            manifest["files"][name]["sha256"] = hashlib.sha256(raw).hexdigest()
            mpath.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "cannot be rewritten"):
                check(root, base_ref)


if __name__ == "__main__":
    unittest.main()
