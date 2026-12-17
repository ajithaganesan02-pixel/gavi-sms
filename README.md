# GaviSMS Platform

Enterprise SMS Gateway & Sandbox Simulator Console for **Gavi Technologies**.

## Architecture

- **Backend**: Python FastAPI + SQLAlchemy 2.0 + PostgreSQL (`port 8003`)
  - Connects to **Android SMS Gateway** Local Server (`POST http://<ip>:8080/message`, `GET http://<ip>:8080/health` with HTTP Basic Auth)
  - **Sandbox Simulator Fallback**: Automatically handles offline/unreachable Android phones (`AUTO_FALLBACK`), supports `FORCE_SANDBOX` and `LIVE_ONLY` modes, configurable simulated latency/failure rate, and simulated delivery/failure webhooks.
  - **SMS Outbox Queue**: PostgreSQL-backed persistent queue with background `asyncio` worker, priority ordering, scheduled sends, exponential backoff retries, and manual retry/cancel/flush.
  - **Sliding-Window Rate Limiter**: Configurable per-minute, per-hour, per-day, and per-recipient cooldown quotas (`QUEUE_DEFER` or HTTP `429 REJECT`).
  - **API Keys**: SHA-256 hashed keys with scopes (`sms:send`, `sms:bulk`, `sms:read`) and per-key rate limits for external GaviTech services.
  - **Bulk SMS**: CSV & multi-recipient paste parser, `{{variable}}` template interpolation, E.164 normalization, deduplication preview, and batch progress tracking.
  - **Live Logs Dashboard**: Structured PostgreSQL event logs + real-time Server-Sent Events (`/api/v1/logs/stream`).
- **Frontend**: React 19 + Vite (`port 5174`)

## Quick Start

### 1. Backend (Port 8003)

```powershell
cd c:\GaviTech\gavisms_platform\backend
copy .env.example .env
# Edit .env with your PostgreSQL DATABASE_URL and Android phone settings
python -m uvicorn app.main:app --host 0.0.0.0 --port 8003 --reload
```

### 2. Frontend (Port 5174)

```powershell
cd c:\GaviTech\gavisms_platform\frontend
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5174` (default seeded operator username: `admin`, password from `DEFAULT_ADMIN_PASSWORD` in `.env`).

## Running Tests

```powershell
cd c:\GaviTech\gavisms_platform
python -m pytest tests -v
```
