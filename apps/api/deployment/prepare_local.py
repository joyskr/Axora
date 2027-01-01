"""Create local-only secrets once; never print or overwrite secret values."""

from pathlib import Path
from secrets import token_hex

root = Path(__file__).resolve().parents[1] / ".secrets"
root.mkdir(mode=0o700, exist_ok=True)
for name in ("postgres_password", "api_password"):
    path = root / name
    if not path.exists():
        with path.open("x", encoding="utf-8") as file:
            path.chmod(0o600)
            file.write(token_hex(32))
print("Local secret files prepared; keep .secrets outside version control.")
