# Repository audit before Lab 5

State as of 24.12.2026, commit `02ff587`. The audit was completed before any code changes.

## 1. Component status

| Component | Status at the start of Lab 5 | Basis |
|---|---|---|
| Backend API (FastAPI) | implemented | `app/`, 34 tests passed, 3 skipped (PostgreSQL required) |
| PostgreSQL + Alembic | implemented | 9 tables, migrations `0001`–`0004`, `uq_telemetry_message_uid` |
| ESP32 IoT client (Wi-Fi) | implemented | `iot-client/`, 38 host tests |
| LLM delay analysis | implemented (backend) | `app/services/llm_analysis_service.py` |
| Web client | **missing** | no frontend files in the repository; the `/dashboard` endpoints are not a web client |
| Android BLE Data Mule | **missing** | no Gradle project |
| BLE in the ESP32 firmware | **missing** | no GATT service in the firmware |
| Deployment | partial | `docker-compose.yml` contained only `db` and `api`, without a web client |

## 2. Problems found

| No. | Problem | Consequence | Solution |
|---|---|---|---|
| A1 | The `lab1-api-1` container kept restarting: the image was built before migration `0004` (`Can't locate revision identified by '0004_global_message_uid'`) | the API did not work in Docker | image rebuilt; the data was not changed |
| A2 | Compose did not pass `JWT_SECRET_KEY` to the container | tokens were signed with a publicly known key from the code | the variable became mandatory; in production the application refuses to start with the default key |
| A3 | `COPY . .` without `.dockerignore` | `.env`, database dumps and `iot-client/include/secrets.h` ended up in the image | `.dockerignore` + copying only the required directories |
| A4 | Default passwords (`iot_password`, `ChangeMe123!`) in compose and `.env.example` | insecure default credentials | values removed, `scripts/init_env.py` generates the secrets |
| A5 | PostgreSQL was published on all interfaces | the database was reachable from the local network | bound to `127.0.0.1` |
| A6 | `sh -c "alembic && uvicorn"`: PID 1 does not forward SIGTERM | the container stopped with exit code 137 | `exec uvicorn` in the entrypoint |
| A7 | `collected_at` without a time zone caused 500 instead of 422 | the IoT client would treat the error as temporary and repeat the request forever | validation error handler fixed |
| A8 | The 422 response returned the `input` field, that is, the submitted password | password leak into the response and client logs | the `input` field was removed |
| A9 | No list of synchronization sessions, events and delivery attempts across all devices, no time series | the web client pages could not be built | only the missing read endpoints were added |

## 3. Existing data

The `lab1_postgres_data` volume already held data from previous laboratory works: 5 devices, 284 messages, 567 delivery attempts, 64 events, 2 sessions. Of these, 279 messages from the physical node `ESP32-NODE-67` (21 and 23.12.2026) have the `acknowledged` status. A backup was created in `backups/` (ignored by Git) before the changes. The Compose project name `lab1` and the volume were kept, and no destructive migrations were run.

## 4. Priorities

1. Restore and secure the deployment (A1–A6), add `/ready` and logging.
2. The web client and the read endpoints it cannot work without.
3. BLE protocol → ESP32 service → Android client.
4. End-to-end testing on an isolated stack, documentation, report.
