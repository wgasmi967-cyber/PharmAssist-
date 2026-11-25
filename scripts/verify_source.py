"""Check source immutability and parse target files without installing dependencies."""
import ast
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = root.parent / "Pharma_ai"
expected = json.loads((root / "docs/source-sha256.json").read_text(encoding="utf-8"))
for name, digest in expected.items():
    assert hashlib.sha256((source / name).read_bytes()).hexdigest() == digest, f"Source changed: {name}"
print(f"Source hashes unchanged: {len(expected)} files")

files = [p for directory in [root / "backend/app", root / "backend/alembic", root / "backend/tests", root / "scripts"] for p in directory.rglob("*.py")]
for path in files:
    ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
print(f"Python syntax valid: {len(files)} files")
for name in ["frontend/package.json", "frontend/tsconfig.json", "backend/seed/prototype.json"]:
    json.loads((root / name).read_text(encoding="utf-8"))
print("JSON manifests and seed parse successfully")
