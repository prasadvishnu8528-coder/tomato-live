# Tomato Live (Phase 1: foundation)

## Architecture
A modular monolith: `api` (HTTP only) -> `services` (business rules) -> `repositories` (queries) -> PostgreSQL.
PostgreSQL is the source of truth. Redis will hold rider locations (GEO) and the ARQ queue.
ARQ workers (Phase 2+) will reuse the same services. 50,000 orders/day averages about 0.6/s;
peaks will be higher and need load testing.

## Data model
- users 1-N restaurants (owner); users 1-1 riders
- users (customer) 1-N orders; restaurants 1-N orders; riders 1-N orders (nullable)
- orders 1-N payments; orders 1-N rider_offers N-1 riders

Database guarantees: `active_orders <= capacity`; one accepted offer per order; one pending offer
per order and rider; one payment row per provider payment id. Phase 2 must still update rider,
order and offer in one transaction with row locks.

## Setup (Windows PowerShell; needs Python 3.12+ and Docker Desktop)
```powershell
cd tomato-live
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
notepad .env
```
In `.env`, paste the printed value into `JWT_SECRET_KEY`. Replace `change-me` everywhere with one
password (letters and digits only, so URLs stay valid).

```powershell
docker compose up -d --wait postgres redis
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```
In a second window:
```powershell
Invoke-RestMethod http://localhost:8000/health
Start-Process http://localhost:8000/docs
.\.venv\Scripts\python.exe -m pytest -v
```
Tests wipe the `_test` database only.

## Troubleshooting
- Port 5432 already used (local PostgreSQL): change the compose mapping to `127.0.0.1:5433:5432`
  and use port 5433 in both database URLs.
- Test database missing, or password changed after first start: the Postgres volume keeps the old
  setup. `docker compose down -v` resets it (deletes all local data).

## Full stack in Docker
`docker compose --profile app up --build`

## Reserved routes (not implemented yet; names are fixed)
- POST /api/orders
- POST /api/orders/{id}/status
- POST /api/riders/{id}/location
- POST /api/riders/{id}/offers/{offerId}/accept
- GET /api/orders/{id}
- GET /api/orders/{id}/track
- GET /api/riders/{id}/offers
- POST /api/payments/webhook
- POST /api/support/ask
- POST /api/eval/actors (test endpoint)
