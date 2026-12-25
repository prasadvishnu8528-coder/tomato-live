# Tomato Live

A backend foundation for a real-time food delivery platform built with **FastAPI, PostgreSQL, Redis, and Docker**.

Tomato Live supports customer authentication, restaurant and menu management, order processing, payment simulation, rider assignment, and order tracking.

## Tech Stack

- **Backend:** Python, FastAPI
- **Database:** PostgreSQL 16
- **Cache & geolocation:** Redis 7
- **ORM:** SQLAlchemy (async)
- **Migrations:** Alembic
- **Authentication:** JWT-based authentication and role-based access control
- **Testing:** Pytest
- **Containerization:** Docker and Docker Compose

## Architecture

Tomato Live follows a modular backend architecture:

- `app/api` — HTTP routes and request handling
- `app/services` — Business logic
- `app/models` — Database models
- `app/schemas` — Request and response validation
- `app/core` — Configuration, security, database and shared infrastructure
- `app/workers` — Background processing

PostgreSQL is the primary source of truth. Redis supports rider geolocation and background processing.

A separate rider assignment worker processes eligible orders asynchronously.

## Implemented Features

- Customer registration and login
- JWT authentication
- Role-based access control
- Restaurant and menu APIs
- Order creation and status management
- Order cancellation rules
- Payment simulation for development and testing
- Payment security checks
- Idempotent order creation
- Rider location updates
- Nearby rider assignment using Redis GEO
- Rider availability and capacity checks
- Background rider assignment worker
- Order tracking endpoint
- Health checks for API, database and Redis
- Structured API error responses
- Database migrations
- Automated test suite

## Order Lifecycle

`pending_payment → placed → accepted → preparing → ready → picked_up → delivered`

Cancellation is supported at eligible stages.

## Local Setup

### Requirements

- Python 3.12+
- Docker Desktop
- Git

### 1. Clone the repository

```powershell
git clone https://github.com/prasadvishnu8528-coder/tomato-live.git
cd tomato-live
```

### 2. Create virtual environment

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 3. Configure environment

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
notepad .env
```

Configure the generated JWT secret and database/Redis settings in `.env`.

For local development, use the Docker Compose host ports:

- PostgreSQL: `localhost:5433`
- Redis: `localhost:6379`
- API: `localhost:8001`

Use the variable names and format defined in `.env.example`.

### 4. Start the complete application

```powershell
docker compose --profile app up --build -d
```

Check the containers:

```powershell
docker compose --profile app ps
```

### 5. Verify the API

```powershell
Invoke-RestMethod http://localhost:8001/health
```

Open API documentation:

```powershell
Start-Process http://localhost:8001/docs
```

## Run Tests

Activate the virtual environment and run:

```powershell
python -m pytest -v
```

The test configuration uses a separate test database. Tests should never be pointed at production data.

## Docker Commands

Start the full stack:

```powershell
docker compose --profile app up -d
```

View logs:

```powershell
docker compose --profile app logs -f
```

View rider worker logs:

```powershell
docker compose logs -f rider-worker
```

Stop containers:

```powershell
docker compose --profile app down
```

**Warning:** `docker compose down -v` also deletes Docker volumes, including local database data.

## API Documentation

FastAPI interactive documentation:

`http://localhost:8001/docs`

OpenAPI JSON:

`http://localhost:8001/openapi.json`

The API documentation is the source of truth for available endpoints and schemas.

## Current Development Status

The backend foundation, automated tests, Docker environment, and asynchronous rider assignment worker are implemented.

The project is still under development. The following areas remain important before production deployment:

- Real payment gateway integration and verified webhooks
- Rider offer and acceptance workflow
- Continuous real-time tracking using SSE or WebSockets
- Production monitoring, logging and alerting
- Database backup and recovery strategy
- Deployment security and secrets management
- Load and stress testing under realistic traffic
- Production infrastructure and scaling validation

**Note:** Passing automated tests does not by itself certify production readiness or a capacity of 50,000 orders per day.

## License

Add a license before distributing or reusing this project.
