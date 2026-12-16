#!/usr/bin/env bash
# Export the backend OpenAPI document to docs/openapi.json (T-602).
# Uses the host venv so it runs without Docker; secrets are throwaway values
# generated at runtime — create_app() only validates them, it opens no
# connection during .openapi().
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/backend"

if [[ ! -x .venv/bin/python ]]; then
  echo "error: backend/.venv not found (run: python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements-dev.txt)" >&2
  exit 1
fi

NANO="$(date +%s%N)"
export JWT_SECRET="ope***${NANO}napi-export-only${NANO}"
export APP_DB_PASSWORD="***${NANO}"
export APP_ENV=dev

.venv/bin/python - <<'PY'
import json
from app.main import create_app

spec = create_app().openapi()
with open("../docs/openapi.json", "w") as fh:
    json.dump(spec, fh, indent=2, sort_keys=True)
    fh.write("\n")
print(f"wrote docs/openapi.json ({len(spec['paths'])} paths)")
PY
