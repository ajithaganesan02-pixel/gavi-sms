# GaviSMS Gateway — Production Deployment Checklist

## 1. Harden Environment (`backend/.env`)
1. Copy `backend/.env.production.example` to `backend/.env`:
   - Set `APP_ENV=production` and `APP_DEBUG=false`.
   - Generate a 64-char hex `JWT_SECRET`:
     ```bash
     python -c "import secrets; print(secrets.token_hex(32))"
     ```
   - Set a strong unique `DEFAULT_ADMIN_PASSWORD`.
   - Point `DATABASE_URL` to your PostgreSQL 15+ database (`gavisms_db`).
   - Restrict `CORS_ORIGINS=https://sms.yourdomain.com`.

## 2. Clean Test Workspaces (Optional Before Go-Live)
Inspect existing workspaces safely in dry-run mode:
```bash
cd gavisms_platform
python deploy/cleanup_test_data.py
# To delete matching VerifySetup / RateUI automated test workspaces:
python deploy/cleanup_test_data.py --execute
```

## 3. Build Frontend Static Assets
```bash
cd gavisms_platform/frontend
npm install
npm run lint
npm run build
```
Built files output to `gavisms_platform/frontend/dist/` (including `gavisms-gateway.apk`).

## 4. Start Backend with Single Worker (`--workers 1`)
Because `worker_manager` (outbox loop) and `device_push_hub` (WebSocket hub) run in-process, launch Uvicorn with **`--workers 1`**:
- Windows Server: `powershell -File gavisms_platform/deploy/run_production.ps1`
- Linux / Ubuntu: `bash gavisms_platform/deploy/run_production.sh`

## 5. Enable HTTPS Reverse Proxy
- **Nginx:** Use `deploy/nginx.conf` (handles TLS `:443`, `15M` upload limit for Bulk Import, WebSocket `/api/v1/devices/ws`, SSE `/api/v1/logs/stream`, `/api/`, `/health`, `/message`, `/3rdparty/`, and SPA fallback).
- **Caddy:** Use `deploy/Caddyfile` for automatic Let's Encrypt HTTPS.

## 6. Post-Deploy Smoke Checks
1. `curl -f https://sms.yourdomain.com/health` -> returns `{"status":"healthy"}`.
2. Open `https://sms.yourdomain.com` -> sign in and verify workspace quota + phone pairing.
3. Open **Phone Setup** -> **Download Android App** (`/api/v1/gateway/apk`) and verify 6-digit pairing works over Mobile Data.
