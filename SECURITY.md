# Security Policy & Architecture Controls — MediSync AI

## 1. API Key Hygiene & Authentication
- Mutating (`POST`) inventory, redistribution, quarantine, and procurement endpoints require an `X-API-Key` header validated by `require_operator()` in `backend/app/security/auth.py`.
- API keys (`MEDISYNC_API_KEY`, `MEDISYNC_SECONDARY_API_KEY`, `GEMINI_API_KEY`) are loaded via environment variables or Google Secret Manager and are never committed to version control or bundled into `frontend/dist/`.
- The frontend stores any entered Operator Key strictly in React memory (`AuthContext`), never in `localStorage`, and supports immediate Sign Out.

## 2. Ephemeral Demo Data Isolation
- `GET /api/v1/auth/demo-credentials` and `POST /api/v1/demo/reset` are gated strictly to `PERSISTENCE_MODE=ephemeral_seeded_demo`.
- In `production` mode, `GET /api/v1/auth/demo-credentials` returns HTTP `403 Forbidden`, ensuring production secrets are never exposed.

## 3. Rate Limiting & HTTP Security Headers
- Configurable in-memory sliding-window rate limiters (`SlidingWindowRateLimiter`) protect `/api/v1/auth/*` (`auth_rate_limit_per_minute`, default `120`) and `/api/v1/ai/*` (`ai_rate_limit_per_minute`, default `60`), returning HTTP `429` when exceeded.
- All HTTP responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy: geolocation=(), microphone=(), camera=()`.

## 4. Non-Root Container Execution & Database Integrity
- The Docker runtime stage (`python:3.12-slim`) creates an unprivileged user `appuser`, assigns ownership of `/app`, `/app/data`, and `/app/backend` to `appuser`, and switches to `USER appuser` before launching `uvicorn` on `${PORT:-8080}`.
- SQLite enforces `PRAGMA foreign_keys = ON`, `CHECK` constraints, `BEGIN IMMEDIATE` atomic transactions, scoped `(idempotency_key, endpoint, actor)` replay protection, and `BEFORE UPDATE`/`BEFORE DELETE` append-only triggers on `inventory_movements`, `custody_events`, and `quarantine_events`.

## 5. Read-Only AI Boundary
- `backend/app/services/gemini_service.py` has zero SQLite connections and zero imports from ledger/mutation services. It only explains pre-computed JSON DTOs and verifies numeric grounding before returning results.
