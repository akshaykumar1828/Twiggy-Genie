#!/usr/bin/env bash
set -eu
export PORT="${PORT:-8080}"
export PUBLIC_ORIGIN="${PUBLIC_ORIGIN:-${RENDER_EXTERNAL_URL:-http://localhost:$PORT}}"
export PUBLIC_ORIGIN="${PUBLIC_ORIGIN%/}"
if [[ -n "${RENDER:-}" && "$PUBLIC_ORIGIN" != https://* ]]; then
  echo 'Set PUBLIC_ORIGIN to the HTTPS service URL.' >&2
  exit 1
fi
python -m backend.app.catalogue
exec python -m uvicorn backend.app.main:app --host 0.0.0.0 --port "$PORT" --workers 1 --no-access-log
