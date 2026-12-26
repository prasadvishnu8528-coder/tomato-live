# Tomato Live — System Architecture

## 1. Overview

Tomato Live is an asynchronous food delivery backend built using FastAPI, PostgreSQL and Redis.

The system separates HTTP request handling, business logic, persistent storage and background rider assignment.

## 2. High-Level Architecture

```text
                 Customer / Restaurant / Rider
                            |
                            v
                      FastAPI API
                            |
             +--------------+--------------+
             |              |              |
             v              v              v
        Authentication   Order API    Rider API
             |              |              |
             +--------------+--------------+
                            |
                            v
                       Services
                            |
                +-----------+-----------+
                |                       |
                v                       v
           PostgreSQL                 Redis
        (persistent data)       (GEO locations,
                                 cache/queue data)
                ^
                |
         Rider Assignment Worker
                |
                v
          Rider Assignment
```

## 3. Technology Responsibilities

| Component | Responsibility |
|---|---|
| FastAPI | HTTP APIs and validation |
| PostgreSQL | Persistent application data |
| SQLAlchemy | Async database access |
| Alembic | Schema migrations |
| Redis | Rider geolocation and background coordination |
| JWT | Authentication |
| Docker Compose | Local service orchestration |
| Pytest | Automated testing |

## 4. Main Data Models

- **User:** Authentication identity and role.
- **Restaurant:** Restaurant details and ownership.
- **MenuItem:** Restaurant menu entries.
- **Order:** Customer order, status, total and assignment.
- **OrderItem:** Individual items in an order.
- **Payment:** Payment status and transaction details.
- **Rider:** Rider availability and delivery capacity.
- **RiderOffer:** Delivery offers sent to riders.

PostgreSQL is the primary source of truth.

## 5. Order Lifecycle

```text
pending_payment
       |
       v
    placed
       |
       v
    accepted
       |
       v
   preparing
       |
       v
     ready
       |
       v
   picked_up
       |
       v
   delivered
```

Cancellation is permitted only at eligible stages according to the order state transition rules.

## 6. Rider Assignment

1. Eligible orders are identified by the background worker.
2. Rider locations are stored in Redis GEO.
3. Nearby riders are searched using geographic distance.
4. Rider availability and capacity are checked.
5. Assignment and offer acceptance are handled through database-backed services.
6. Rider assignment runs independently of the customer HTTP request.

## 7. Payment Flow

1. Customer initiates a payment.
2. Development mode supports mock payment simulation.
3. Payment webhook verifies the timestamp and HMAC signature.
4. Duplicate webhook events are handled idempotently.
5. Valid payment updates the payment and order state.

Production payment processing requires a real payment provider integration.

## 8. Authentication and Authorization

JWT tokens authenticate API requests.

Role-based authorization distinguishes customers, restaurant owners, riders and administrators.

Sensitive operations verify the authenticated user's ownership or role.

## 9. Real-Time Tracking

Rider location updates are stored in Redis.

Order tracking APIs expose current order and rider information to authorized customers. WebSocket tracking is available for real-time communication.

## 10. Reliability and Engineering Decisions

- Async database operations support concurrent requests.
- Database constraints protect important data relationships.
- Idempotency keys prevent duplicate order creation.
- State transition validation prevents invalid order updates.
- Redis supports fast geographic rider lookup.
- Background workers keep rider assignment outside the request lifecycle.
- Automated tests validate API and service behavior.

## 11. Testing

Latest automated test result:

**177 passed**

Tests are executed using Pytest against a separate test database.

## 12. Known Limitations

- Mock payments are not a replacement for a real payment gateway.
- Production-scale throughput requires load testing and infrastructure validation.
- Monitoring, alerting and disaster recovery require production configuration.
- Real-time tracking and rider dispatch should be validated under concurrent production-like workloads.
