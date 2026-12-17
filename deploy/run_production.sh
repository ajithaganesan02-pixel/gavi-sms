#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd "${SCRIPT_DIR}/../backend" && pwd)"
ENV_FILE="${BACKEND_DIR}/.env"

if [ ! -f "${ENV_FILE}" ]; then
  echo "Error: Missing ${ENV_FILE}. Copy .env.production.example to .env first." >&2
  exit 1
fi

set -a
# shellcheck source=/dev/null
source "${ENV_FILE}"
set +a

if [ -z "${JWT_SECRET:-}" ] || [[ "${JWT_SECRET}" == \<* ]]; then
  echo "Error: JWT_SECRET must be set in ${ENV_FILE}." >&2
  exit 1
fi

if [ -z "${DEFAULT_ADMIN_PASSWORD:-}" ] || [[ "${DEFAULT_ADMIN_PASSWORD}" == "<SET_STRONG_UNIQUE_PASSWORD>" ]] || [[ "${DEFAULT_ADMIN_PASSWORD}" == "gavi_sms_admin_2026" ]] || [[ "${DEFAULT_ADMIN_PASSWORD}" == "change_me_operator_pass" ]]; then
  echo "Error: Replace sample DEFAULT_ADMIN_PASSWORD in ${ENV_FILE} before production launch." >&2
  exit 1
fi

echo "Starting GaviSMS Backend on 127.0.0.1:8003 (workers=1)..."
cd "${BACKEND_DIR}"
exec python3 -m uvicorn app.main:app \
  --host 127.0.0.1 \
  --port 8003 \
  --workers 1 \
  --proxy-headers \
  --forwarded-allow-ips="127.0.0.1"
