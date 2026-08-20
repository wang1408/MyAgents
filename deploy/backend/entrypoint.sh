#!/bin/sh
set -eu

python -m alembic upgrade head

case "${MEDIGUIDE_SEED_DEMO_DATA:-false}" in
  true|TRUE|1|yes|YES)
    python scripts/seed_data.py
    ;;
  false|FALSE|0|no|NO|"")
    ;;
  *)
    echo "MEDIGUIDE_SEED_DEMO_DATA must be a boolean value" >&2
    exit 2
    ;;
esac

exec python -m uvicorn app.main:create_app \
  --factory \
  --host "${MEDIGUIDE_HOST:-0.0.0.0}" \
  --port "${MEDIGUIDE_PORT:-8000}" \
  --workers "${MEDIGUIDE_WORKERS:-2}" \
  --no-access-log
