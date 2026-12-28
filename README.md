# 🍅 Tomato Live

**Tomato Live** is a food ordering and delivery application built with FastAPI, React, PostgreSQL and Redis. It provides customer authentication, restaurant/menu browsing, order management, rider assignment and order tracking.

> **Project status:** Development / demo deployment. A real payment gateway, production monitoring and load validation are not yet implemented. Do not use this project to process real payments.

## Live Demo

| Component | Link |
|---|---|
| Customer frontend | https://tomato-live-frontend-s1oa.onrender.com |
| Backend API | https://tomato-live-api-t6ng.onrender.com |
| Interactive API docs | https://tomato-live-api-t6ng.onrender.com/docs |
| GitHub repository | https://github.com/prasadvishnu8528-coder/tomato-live |
## Restaurant Dashboard Demo Login

Use the following credentials to access the restaurant dashboard:

- **Email:** mcdonalds.owner@example.com
- **Password:** vishnu@12345

**Dashboard:** https://tomato-live-frontend-s1oa.onrender.com/

The live links are provided for demonstration. Availability depends on the current hosting deployment and service configuration.

## Features

- Customer registration and login
- JWT authentication and role-based access control
- Restaurant listing and menu APIs
- Cart and order creation
- Order status lifecycle and cancellation rules
- Payment simulation for local development/testing
- Production safeguards that prevent mock payments from being used as real payments
- Idempotency support for order creation
- Rider location updates and nearby-rider lookup using Redis GEO
- Rider availability and capacity checks
- Background rider-assignment worker
- Order tracking endpoint
- Structured API error responses
- PostgreSQL schema migrations with Alembic
- Automated tests

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy (async) |
| Migrations | Alembic |
| Cache / geolocation | Redis |
| Authentication | JWT, pwdlib |
| API validation | Pydantic |
| Testing | Pytest |
| Containers | Docker, Docker Compose |
| Hosting | Render |

## Architecture

- `frontend/` — React user interface
- `app/api/` — FastAPI route handlers
- `app/services/` — business logic
- `app/models/` — database models
- `app/schemas/` — request/response schemas
- `app/core/` — configuration, authentication, database and Redis utilities
- `app/workers/` — background worker processes
- `alembic/` — database migrations
- `tests/` — automated tests
- `scripts/` — helper and database initialization scripts

PostgreSQL stores application data. Redis supports rider geolocation and related coordination. The rider-assignment worker processes eligible orders outside the customer-facing HTTP request.

## Order Lifecycle

`pending_payment → placed → accepted → preparing → ready → picked_up → delivered`

Cancellation is permitted only at eligible stages according to the backend order rules.

## Run Locally (Windows PowerShell)

### Prerequisites

- Python 3.12
- Node.js (for frontend development)
- Docker Desktop with Docker Compose
- Git

### 1. Clone the repository

```powershell
git clone https://github.com/prasadvishnu8528-coder/tomato-live.git
cd tomato-live
```

### 2. Configure the backend

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Generate a strong JWT secret:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Add the generated value and the required database, Redis and application settings to `.env`. Use the variable names shown in `.env.example`. Never commit `.env` or share production credentials.

### 3. Start backend services

```powershell
docker compose --profile app up --build -d
docker compose --profile app ps
```

The local Compose configuration maps the services to these host ports:

- API: `http://localhost:8001`
- PostgreSQL: `localhost:5433`
- Redis: `localhost:6379`

### 4. Open API documentation

Open:

```text
http://localhost:8001/docs
```

Health check:

```powershell
Invoke-RestMethod http://localhost:8001/health
```

### 5. Run the frontend

Open a second PowerShell terminal:

```powershell
cd frontend
npm install
npm run dev
```

Use the frontend's configured API base URL for your local backend. If you set `VITE_API_BASE_URL`, point it to the local API URL and restart the Vite development server after changing the variable.

## Run Tests

From the repository root, activate the virtual environment and run:

```powershell
python -m pytest -v
```

The test setup uses a separate test database. **Never point tests at the production database.**

Latest recorded project test run: **121 tests passed**, with **96% total coverage**. Results can change as the code evolves; run the test suite again against the current checkout to verify.

## Deployment Notes (Render)

The backend requires correctly configured environment variables in the **tomato-live-api** service.

- `DATABASE_URL`: use the PostgreSQL **Internal Database URL**. The application uses SQLAlchemy async with `asyncpg`; the URL must resolve to the `postgresql+asyncpg://` driver scheme.
- `REDIS_URL`: use the Redis **Internal Redis URL**, beginning with `redis://` or `rediss://`.
- `JWT_SECRET_KEY`: use a strong, unique secret.
- `ENVIRONMENT`: set to `production` for production deployment.
- `MOCK_PAYMENT_ENABLED`: keep disabled in production.

Do not paste credentials into README, source code, screenshots or public issues. Rotate any database or Redis credentials that have been exposed.

The frontend service must be configured with the correct backend API base URL for the deployed API. After changing environment variables, redeploy the affected Render service and check its logs and health endpoint.

## Important Limitations / Future Work

- Integrate a real payment provider and verify payment webhooks.
- Complete the rider offer/acceptance workflow.
- Add continuous live updates using SSE or WebSockets where required.
- Add production-grade monitoring, alerting and structured log aggregation.
- Establish automated database backups and recovery procedures.
- Perform security review and realistic load/stress testing.
- Validate infrastructure and scaling before making any high-volume capacity claims.

Automated tests and a successful demo deployment do not by themselves establish production readiness or prove support for 50,000 orders per day.

## License

No license has been added yet. All rights are reserved unless a license is added to this repository.
