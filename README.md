# IoT Data Delivery Control System for Intermittent Communication Channels

A software system for monitoring and controlling the delivery of IoT telemetry, built on the principles of **Store-and-Forward** and **Delay-Tolerant Networking (DTN)**.

| Component | Directory | Status |
|---|---|---|
| Backend API (FastAPI) and PostgreSQL 16 | `app/`, `alembic/` | works, verified |
| Web client (React, nginx) | `web/` | works, verified |
| ESP32 IoT client | `iot-client/` | works over Wi-Fi; the BLE build awaits verification on the board |
| Android BLE Data Mule (Kotlin) | `android/` | core verified on a simulator; APK built, not yet verified on a phone |

![Architecture](docs/lab5/diagrams/en/01_architecture.png)

**Laboratory Work No. 5** (deployment and demonstration): [`docs/lab5/`](docs/lab5/README.md) – [**user guide**](docs/lab5/USER_GUIDE.md), [deployment](docs/lab5/DEPLOYMENT.md), [configuration](docs/lab5/CONFIGURATION.md), [testing](docs/lab5/TESTING.md), [architecture](docs/lab5/ARCHITECTURE.md), [report (in Ukrainian)](docs/lab5/REPORT.pdf).

The project provides reliable reception, storage, deduplication and synchronization of telemetry data from ESP32 devices even when the network connection is unstable or intermittent.

The server side is implemented with **FastAPI**, **PostgreSQL 16**, **SQLAlchemy 2.0**, **Alembic** and **Pydantic v2**.

## Main features

### 1. IoT device management

- Registration and management of ESP32 nodes.
- Device identification by a unique `device_uid`.
- Device status control: active, inactive and the other statuses supported by the system.
- Soft deactivation of devices with historical data preserved.
- Tracking of the last device activity.
- Viewing telemetry, delivery history and connection events.

### 2. Receiving and processing telemetry

- Receiving telemetry messages from the ESP32 and the Android BLE Data Mule.
- Support for single and batch message submission.
- Storing temperature, light level, priority and the source of the message.
- Separate storage of `collected_at` (when the device collected the data) and `received_at` (when the server received it).
- Input validation with Pydantic.
- Handling of validation errors, conflicts and repeated delivery attempts.

### 3. Idempotency and deduplication

- Global uniqueness of `message_uid` at the database level.
- Detection of repeated messages regardless of how they arrive.
- If a message with the same UID has already arrived from the same device, the repeated request is processed as a duplicate.
- If the UID arrived from another device, the server returns `409 Conflict`.
- Protection against duplicate records when identical messages arrive concurrently.
- Storing information about delivery attempts, including retransmissions.

### 4. Delivery acknowledgement and synchronization

- Acknowledgement of received messages (ACK).
- Tracking of delivery attempts in `delivery_attempts`.
- Creating and completing synchronization sessions of the Android client.
- Counting received, successfully synchronized and duplicated messages.
- Server-side updates of the synchronization counters.
- Protection of the counters from being overwritten with values sent by the client.
- Checking that a message belongs to the device and the synchronization session.
- Protection against accepting new messages after a session has been completed.

The session counters have the following meaning:

| Counter | Meaning |
|---|---|
| `messages_received` | Number of successfully processed messages, including duplicates |
| `messages_synchronized` | Number of new unique messages |
| `messages_duplicated` | Number of messages identified as duplicates |

The counters are updated atomically at the database level to avoid lost updates when requests are processed in parallel.

### 5. Logging and monitoring

- Storing device connection and disconnection events in `connection_events`.
- Tracking synchronization sessions in `synchronization_sessions`.
- Storing delivery attempts in `delivery_attempts`.
- Collecting statistics on telemetry and delivery delays.
- Producing aggregated indicators for the monitoring dashboard.
- Viewing message queues by priority.
- Obtaining information about device status and synchronization results.

### 6. Authentication and role-based access control (RBAC)

The API is protected by **JWT Bearer Token** authentication and role-based access restrictions.

The following roles are supported:

| Role | Purpose |
|---|---|
| `ADMIN` | Full access to administrative operations and system management |
| `OPERATOR` | Operational device management, viewing data and performing permitted operations |
| `VIEWER` | Viewing information without administrative changes |
| `DEVICE` | Technical identity of an IoT device for sending telemetry and performing permitted operations |

Role checks apply to the main API routes. For devices with the `DEVICE` role, the server also checks that the requested resource belongs to that device.

### 7. System administration

The administrative part provides:

- Creating and viewing user accounts.
- Editing user profiles.
- Assigning and changing roles.
- Blocking and activating accounts.
- Administration of IoT devices.
- Viewing and changing the permitted system parameters.
- Viewing the log of administrative actions.
- Access control for administrative operations.

To protect the system, the last active administrator cannot be demoted, blocked or deactivated.

Passwords are stored as hashes. Secrets and passwords are never returned through the API.

The first administrator account is created with a local command, not through a public endpoint.

### 8. LLM analysis of delivery delays

An integration with an OpenAI-compatible LLM API is provided for analysing the causes of telemetry delivery delays.

Main features:

- Analysis of the data of a specific device for a selected time period.
- Use of the history of connection events, telemetry, delivery attempts and synchronization sessions.
- Storing analysis results in `llm_analyses`.
- Viewing the list of analyses and individual results.

The LLM is used only for analytical tasks and does not change the state of telemetry, delivery or synchronization. If the LLM provider is unavailable, the main reception and synchronization operations keep working.

## Technology stack

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| FastAPI | REST API development |
| PostgreSQL 16 | Relational database |
| SQLAlchemy 2.0 | ORM and database access |
| Alembic | Database schema migrations |
| Pydantic v2 | Data validation and serialization |
| JWT | Authentication |
| bcrypt | Password hashing |
| pytest | Automated testing |
| Docker Compose | Containerization and running the services |
| React, TypeScript, Vite, nginx | Web client |
| ESP32 (Arduino, PlatformIO), LittleFS | IoT client |
| Kotlin, Room, WorkManager | Android BLE Data Mule |

## Project structure

- `app/` — main source code of the server side:
  - `core/` — configuration, security, database connection and shared components;
  - `models/` — ORM database models;
  - `schemas/` — Pydantic request and response schemas;
  - `repositories/` — data access layer;
  - `services/` — business logic of the system;
  - `api/v1/` — REST API and routing;
  - `main.py` — FastAPI entry point.
- `alembic/` — database configuration and migrations.
- `web/` — web client.
- `iot-client/` — ESP32 firmware.
- `android/` — Android BLE Data Mule.
- `tests/` — automated tests of the database, API, business logic and concurrent processing.
- `docs/` — system documentation and diagrams.
- `scripts/` — helper scripts, including administrator creation.
- `Dockerfile` — API Docker image configuration.
- `docker-compose.yml` — service startup configuration.
- `.env.example` — sample environment variable configuration.
- `requirements.txt` — Python dependencies.

## Running locally with Docker Compose

The recommended way to run the system with PostgreSQL 16.

1. Create the environment configuration file:

   ```powershell
   python scripts/init_env.py
   ```

   The script generates random secrets. The project has no default passwords.

2. If necessary, edit the ports in `.env`.

3. Start the services:

   ```powershell
   docker compose up -d --build --wait
   ```

4. After startup, open:

   - Web client: http://localhost:3000
   - Swagger UI: http://localhost:8000/docs
   - ReDoc: http://localhost:8000/redoc
   - Healthcheck: http://localhost:8000/health, readiness: http://localhost:8000/ready

Database migrations are applied when the `api` container starts. Backups, network access, flashing the ESP32 and building the Android application are described in [`docs/lab5/DEPLOYMENT.md`](docs/lab5/DEPLOYMENT.md).

## Running locally without Docker

### 1. Create a virtual environment

```powershell
python -m venv .venv
```

### 2. Activate the environment

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Install the dependencies

```powershell
pip install -r requirements.txt
```

### 4. Configure the environment variables

Create `.env` from `.env.example` and set `DATABASE_URL`.

Example of a PostgreSQL connection:

```env
DATABASE_URL=postgresql+psycopg://<user>:<password>@localhost:5432/iot_delivery_db
```

SQLite can also be used for local prototyping if the project configuration and migrations support that mode.

### 5. Apply the migrations

```powershell
alembic upgrade head
```

### 6. Start the server

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

## Administration and authentication

### Creating an administrator

The first administrator is created with a local command:

```powershell
python -m scripts.create_admin
```

After creating the account, sign in through:

```http
POST /api/v1/auth/login
```

Send the received `access_token` in the request header:

```http
Authorization: Bearer <token>
```

### Main administrative routes

| Method | Endpoint | Purpose |
|---|---|---|
| GET / POST | `/api/v1/admin/users` | View and create users |
| GET / PATCH | `/api/v1/admin/users/{user_id}` | View and edit a profile |
| PATCH | `/api/v1/admin/users/{user_id}/role` | Change a user's role |
| PATCH | `/api/v1/admin/users/{user_id}/status` | Change a user's status |
| GET | `/api/v1/admin/devices` | View devices |
| PATCH | `/api/v1/admin/devices/{device_id}/status` | Change a device's status |
| GET / PATCH | `/api/v1/admin/settings` | View and change system parameters |
| GET | `/api/v1/admin/audit-logs` | View the log of administrative actions |
| GET | `/api/v1/auth/me` | Get information about the current user |

## LLM delay explanations

Delivery delays are analysed with an OpenAI-compatible Chat Completions API.

Main routes:

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/analytics/delay-explanations` | Create a delay analysis |
| GET | `/api/v1/analytics/delay-explanations` | View saved analyses |
| GET | `/api/v1/analytics/delay-explanations/{analysis_id}` | Get an individual result |

Example `.env` configuration:

```env
LLM_PROVIDER_URL=http://host.docker.internal:11434/v1/chat/completions
LLM_MODEL_NAME=your-local-model
LLM_API_KEY=
LLM_TIMEOUT_SECONDS=45
```

`LLM_PROVIDER_URL` must contain the full address of an OpenAI-compatible Chat Completions endpoint.

For a local Ollama running on the host system while the API runs in Docker, `host.docker.internal` is normally used.

Do not add `.env`, API keys or other secrets to the Git repository.

## Testing

The project contains automated tests that verify:

- database models and constraints;
- the REST API and HTTP responses;
- authentication and role checks;
- the business logic of receiving telemetry;
- global uniqueness of `message_uid`;
- message deduplication;
- correctness of the synchronization counters;
- session completion;
- administrative operations;
- concurrent request processing.

### Running the main test suite

```powershell
python -m pytest -v
```

The standard test suite uses the test database configuration defined in `tests/conftest.py`.

### PostgreSQL concurrency tests

Separate tests verify concurrent operation with PostgreSQL:

- parallel reception of different messages without losing counter updates;
- simultaneous submission of messages with the same UID;
- concurrent reception of a message and completion of a synchronization session.

To run them, create a separate PostgreSQL test database and set `TEST_DATABASE_URL`.

Example:

```powershell
$env:TEST_DATABASE_URL="postgresql+psycopg://<user>:<password>@localhost:5432/iot_delivery_test"
```

Run:

```powershell
python -m pytest tests/test_concurrency.py -v
```

**Important:** `TEST_DATABASE_URL` must point to a separate test database whose name contains `test`. Do not use the main project database for concurrency tests. Do not run the whole suite with this variable set: the other tests drop the tables of the test database.

## Database migrations

To apply new migrations:

```powershell
alembic upgrade head
```

For the Docker environment:

```powershell
docker compose exec api alembic upgrade head
```

Creating a new migration:

```powershell
alembic revision --autogenerate -m "migration description"
```

## Architectural principles

The system is built on the following principles:

- **Store-and-Forward** — temporary storage of data on client devices with later transmission once the connection is restored.
- **Delay-Tolerant Networking (DTN)** — support for data transmission over an unstable or intermittent connection.
- **Idempotency** — retransmitting a message does not create duplicate records.
- **Global UID uniqueness** — every telemetry message has a globally unique identifier.
- **Atomic database operations** — critical counter updates are performed atomically.
- **Role-Based Access Control** — access to resources is determined by the user's role.
- **Auditability** — the history of events, delivery attempts and administrative operations is preserved.
- **Separation of concerns** — the API, business logic, data access and models are separated.
- **Fault tolerance** — analytical components do not block the main process of receiving and storing telemetry.

The project is developed as the server side of an integrated IoT system that combines ESP32 devices, the Android BLE Data Mule, the backend API and a PostgreSQL database.

## ESP32 IoT client (Laboratory Work No. 4)

The ESP32 firmware (DHT22, BH1750, network availability switch) is located in [`iot-client/`](iot-client/) and uses the existing routes `POST /api/v1/auth/login`, `POST /api/v1/telemetry`, `POST /api/v1/telemetry/{id}/ack` and `POST /api/v1/devices/{id}/events` without changes to the server side. Documentation and report (in Ukrainian): [`docs/lab4/`](docs/lab4/). Contract tests: `tests/test_iot_client_contract.py`.
