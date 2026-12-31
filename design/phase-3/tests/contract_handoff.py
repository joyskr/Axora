"""Verify the D-100 handoff references every public browser operation, no internal/webhook."""
import re
from pathlib import Path
import yaml
root=Path(__file__).resolve().parents[3]
# Actual repo root at parents[3]; optional alternate contract root for isolated test bundles.
import os
root=Path(os.getenv("AXORA_CONTRACT_ROOT",str(root)))
handoff=Path(__file__).resolve().parents[1]/"HANDOFF.md"
d=yaml.safe_load((root/"contracts/generated/openapi.bundle.yaml").read_text())
assert d["info"]["version"]=="1.0.0"
operations={o["operationId"] for path,p in d["paths"].items() for o in p.values() if path.startswith("/api/v1/") and not path.startswith("/api/v1/webhooks/") and isinstance(o,dict) and "operationId" in o}
rows=[line.split("|")[2].strip() for line in handoff.read_text().splitlines() if line.startswith("| ") and not line.startswith("| Prototype")]
listed={x.strip() for row in rows for x in row.split(",")}
assert listed==operations,{"unknown":listed-operations,"missing":operations-listed}
assert "VIDEO_UPSCALE" not in d["components"]["schemas"]["GenerationType"]["enum"],"Revisit handoff gap after approved successor"
print(f"PASS handoff references all {len(operations)} browser operations, excludes webhook/private worker operations, confirms video-upscale contract gap")
