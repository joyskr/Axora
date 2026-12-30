"""Conservative frozen v1.0.0 contract gate; not a general OpenAPI diff engine.

Existing v1 interfaces must remain semantically identical, including permissions,
events and worker payloads. Additions or other edits need an explicitly approved,
versioned successor and gate update; never rewrite the initial frozen snapshot.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re
import subprocess
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
FROZEN = "contracts/baselines/v1.0.0"
SOURCES = {
    "openapi.bundle.yaml": "generated/openapi.bundle.yaml",
    "event-envelope.v1.schema.json": "events/event-envelope.v1.schema.json",
    "worker-job.v1.schema.json": "jobs/worker-job.v1.schema.json",
    "access-matrix.yaml": "access-matrix.yaml",
}


def canonical(raw: bytes, filename: str) -> str:
    obj = json.loads(raw) if filename.endswith(".json") else yaml.safe_load(raw)
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False)


def assert_same_contract(snapshot: bytes, candidate: bytes, filename: str) -> None:
    if canonical(snapshot, filename) != canonical(candidate, filename):
        raise ValueError(f"{filename}: frozen v1.0.0 changed; obtain approval for a versioned successor (do not overwrite the baseline)")


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.STDOUT)


def check_previous_baseline(root: Path, base_ref: str) -> None:
    # CI provides a commit SHA, not a user-controlled command or revision expression.
    if not re.fullmatch(r"[0-9a-f]{40}", base_ref):
        raise ValueError("base_ref must be a full Git commit SHA")
    if base_ref == "0" * 40:
        print("Initial branch push: no previous commit")
        return
    git(root, "cat-file", "-e", base_ref + "^{commit}")
    previous = git(root, "ls-tree", "-r", "--name-only", base_ref, "--", FROZEN).decode().splitlines()
    if not previous:
        print("Previous commit has no frozen baseline: initial approval")
        return
    expected = {f"{FROZEN}/{name}" for name in [*SOURCES, "manifest.json"]}
    if set(previous) != expected:
        raise ValueError("Previous frozen baseline is incomplete or unexpected")
    for path in sorted(expected):
        if git(root, "show", f"{base_ref}:{path}") != (root / path).read_bytes():
            raise ValueError(f"Frozen baseline cannot be rewritten: {path}")


def check(root: Path, base_ref: str = "") -> None:
    folder = root / FROZEN
    manifest = json.loads((folder / "manifest.json").read_text())
    if manifest.get("version") != "1.0.0" or set(manifest["files"]) != set(SOURCES):
        raise ValueError("Unexpected v1.0.0 manifest file inventory")
    if {p.name for p in folder.iterdir()} != {*SOURCES, "manifest.json"}:
        raise ValueError("Unexpected v1.0.0 baseline inventory")
    if base_ref:
        check_previous_baseline(root, base_ref)
    for filename, source in SOURCES.items():
        snapshot = (folder / filename).read_bytes()
        meta = manifest["files"][filename]
        if meta["source"] != source or hashlib.sha256(snapshot).hexdigest() != meta["sha256"]:
            raise ValueError(f"Frozen baseline checksum/source mismatch: {filename}")
        assert_same_contract(snapshot, (root / "contracts" / source).read_bytes(), filename)
    if yaml.safe_load((folder / "openapi.bundle.yaml").read_text())["info"]["version"] != "1.0.0":
        raise ValueError("OpenAPI baseline version is not 1.0.0")
    print("PASS frozen v1.0.0 OpenAPI, event, worker-job and RBAC contracts (conservative exact semantic comparison)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-ref", default="", help="Previous/base Git commit SHA; protect frozen snapshots against rewriting")
    args = parser.parse_args()
    try:
        check(ROOT, args.base_ref)
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"FAIL compatibility gate: {exc}")
