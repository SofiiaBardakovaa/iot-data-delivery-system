# Architecture

![General architecture](diagrams/en/01_architecture.png)

| Component | Technologies | Directory |
|---|---|---|
| IoT client | ESP32, Arduino, PlatformIO, LittleFS, ArduinoJson; NimBLE in the `esp32dev_ble` build | `iot-client/` |
| Backend | Python, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2 | `app/`, `alembic/` |
| Database | PostgreSQL 16 | `postgres_data` volume |
| Web client | React, TypeScript, Vite, TanStack Query, Recharts, nginx | `web/` |
| Android Data Mule | Kotlin, Coroutines, Room, WorkManager, Compose | `android/` |

## Decisions

**Docker Compose.** The system consists of three services on one computer. Compose describes their network, startup
order, health checks and volume in a single file. Kubernetes would add complexity with no benefit for one host.

**PostgreSQL.** Delivery needs uniqueness constraints, transactions and row locking under concurrent requests.
The database has been in use since Lab 2, so the data was preserved.

**React + Vite instead of Next.js.** An interface behind a login page does not need server-side rendering. nginx serves
the static files, so the deployment has no additional Node.js process.

**One origin for the page and the API.** The browser only talks to nginx (`:3000`), which forwards `/api` and `/ready`
to the `api` service. The requests are not cross-origin, so the web client does not need CORS.

## Deployment and network

![Deployment](diagrams/en/02_docker.png)

The containers run as unprivileged users. Startup is ordered by health checks: `db` → `api`
(migrations, `/ready`) → `web`. PID 1 of the `api` container is uvicorn itself, so `docker stop` shuts it down cleanly.

## Data delivery

* **Store-and-Forward.** The ESP32 first writes a measurement to LittleFS and only then sends it. The record is deleted
  after the server acknowledges it, so neither a reboot nor a connection loss causes data loss.
* **Retries.** The pause grows exponentially with a random component so that nodes do not contact the server all at once.
* **Deduplication.** The `message_uid` is created once on the device and is unique in the database. A repeat receives
  `200` with `is_duplicate = true` instead of creating a second record.
* **ACK.** A separate request moves the message to the `acknowledged` state. A repeated ACK changes nothing.
* **Concurrent repeats.** The message row is locked (`SELECT … FOR UPDATE`) before an attempt is numbered. This fix was
  made in Lab 5: previously, simultaneous copies of one message received `409`.

![Store-and-Forward](diagrams/en/06_store_and_forward.png)

## Data Mule

The phone collects copies of the records over BLE and sends them within a synchronization session. Only a server
acknowledgement, which the phone brings on its next visit, permits deleting a record from the ESP32.
Details: [BLE_PROTOCOL.md](BLE_PROTOCOL.md).

`android/core` does not depend on Android, so the protocol, synchronization and HTTP client were tested on a computer.

![Data Mule](diagrams/en/04_data_mule.png)

## Authentication and access

Signing in returns a JWT (HS256). Every request checks the signature, the expiry and the current account status in the
database, so blocking takes effect immediately. The server defines permissions with the `require_roles` function; the
web client only hides unavailable actions.

![Roles](diagrams/en/07_rbac.png)

The web client keeps the token in `sessionStorage`: it disappears when the tab is closed but is accessible to page
scripts. Blocking third-party scripts reduces the risk, but the open Internet requires HTTPS and an `HttpOnly` cookie.

## Error handling

| Level | Behaviour |
|---|---|
| API | a single format `{"error": {"code", "message"}}`; validation errors do not return the submitted values |
| Web client | messages in English and a retry button; after a 401, the login page |
| ESP32 | temporary errors are retried, configuration errors pause delivery, the data is kept |
| Android | the message stays `PENDING`, WorkManager retries when a network is available |

## Known limitations

* Local network traffic is not encrypted: HTTPS and certificates are not part of the laboratory deployment.
* An ACK is recorded as the next `delivery_attempts` row, so the older `repeated_attempts` counters include it.
  The web client shows the real retransmissions through `/dashboard/attempts?repeated_only=true`.
* The `llm_analytics_enabled` and `log_level` settings in the database are informational; the `.env` variables apply.
* The LLM suggests possible causes of delays and can be wrong.
* The Vision and Scope document defers the Bundle Protocol, scaling to many nodes and Edge AI to later versions.
