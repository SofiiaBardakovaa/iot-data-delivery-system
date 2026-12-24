# Requirements traceability matrix

Requirements MF-1…MF-5 come from the Vision and Scope document (Lab 1), D from the Lab 5 assignment. Statuses: `TESTED`:
implemented and verified automatically; `IMPLEMENTED`: the code exists but is not fully verified;
`HARDWARE VERIFICATION REQUIRED`: the logic was verified on a computer, a hardware check is needed;
`OUT OF SCOPE`: deferred to later versions. The evidence files are in `docs/lab5/evidence/`.

| ID | Requirement | Component | File or endpoint | Status | Method | Result | Evidence |
|---|---|---|---|---|---|---|---|
| MF-1.1 | reading DHT22 and BH1750 | ESP32 | `src/sensor_manager.cpp` | HARDWARE VERIFICATION REQUIRED | value validation tests, build | logic passed; both sensors gave readings on the board for 4 min on 24.12.2026, BH1750 stability not confirmed | `firmware_native_tests.txt` |
| MF-1.2 | unique `message_uid` | ESP32 | `telemetry_record.cpp` | TESTED | unit | passed | `firmware_native_tests.txt` |
| MF-1.3 | local LittleFS buffer | ESP32 | `message_queue.cpp` | HARDWARE VERIFICATION REQUIRED | unit with a simulated file system | passed | `firmware_native_tests.txt` |
| MF-1.4 | connection loss simulation switch | ESP32 | `switch_logic.cpp`, `network_manager.cpp` | HARDWARE VERIFICATION REQUIRED | unit | passed | `firmware_native_tests.txt` |
| MF-2.1 | receiving telemetry | Backend | `POST /telemetry`, `/telemetry/batch` | TESTED | pytest, scenario 1 | passed | `pytest_sqlite.txt`, `e2e_scenarios.json` |
| MF-2.2 | device registration | Backend, Web | `POST /devices` | TESTED | pytest, browser | passed | `web_browser_tests.txt` |
| MF-2.3 | ACK | Backend, ESP32 | `POST /telemetry/{id}/ack` | TESTED | scenarios 1, 4 | passed | `e2e_scenarios.json` |
| MF-2.4 | deduplication | Backend | `telemetry_service.py`, `uq_telemetry_message_uid` | TESTED | concurrency tests, scenario 4 | passed | `pytest_postgresql.txt` |
| MF-2.5 | exponential retries with jitter | ESP32 | `backoff.cpp`, `delivery_manager.cpp` | TESTED | unit, scenario 2 | passed | `firmware_native_tests.txt` |
| MF-2.6 | priorities and statistics | Backend, Web | `/dashboard/queues`, `/statistics` | TESTED | pytest, browser | passed | `pytest_sqlite.txt` |
| MF-3.1 | identification by QR code | Android | `Pairing`, `ScannerScreen.kt` | IMPLEMENTED | code parsing and scanner layout unit tests | passed; the new scanner is not verified with a camera | `android_core_tests.txt`, `android_app_build.txt` |
| MF-3.2 | BLE discovery and connection | Android, ESP32 | `AndroidBleLink.kt`, `ble_mule_service.cpp` | HARDWARE VERIFICATION REQUIRED | firmware and APK build | both parts compiled; not verified over radio | `firmware_builds.txt`, `android_app_build.txt` |
| MF-3.3 | reading the buffer in chunks, integrity | Android, ESP32 | `DeviceCollector.kt`, `mule_protocol.cpp` | HARDWARE VERIFICATION REQUIRED | Kotlin client with the C++ simulator | passed (simulation) | `android_core_tests.txt` |
| MF-3.4 | local Room database | Android | `data/Database.kt` | IMPLEMENTED | instrumented test | code and test compiled, the test was not run | `android_app_build.txt` |
| MF-3.5 | synchronization when the Internet returns | Android, Backend | `SyncEngine.kt`, `/sync/sessions` | TESTED | scenario 6 with the real server | logic passed; launch through WorkManager not verified | `android_core_tests.txt` |
| MF-3.6 | connection loss, no duplicates | Android, ESP32 | `DeviceCollector.kt` | HARDWARE VERIFICATION REQUIRED | simulated losses and disconnections | passed (simulation) | `android_core_tests.txt` |
| MF-4.1 | LLM delay explanations | Backend, Web | `/analytics/delay-explanations` | TESTED | pytest with a substituted provider, scenario 7 | passed; a real provider was not called in Lab 5 | `pytest_sqlite.txt` |
| MF-5.1 | overview, devices, channel status | Web | `/`, `/devices` | TESTED | Playwright | passed | `web_browser_tests.txt` |
| MF-5.2 | queues, priorities, delivery statuses | Web | `/`, `/delivery`, `/attempts` | TESTED | Playwright | passed | `web_browser_tests.txt` |
| MF-5.3 | event log | Web | `/events` | TESTED | Playwright | passed | `web_browser_tests.txt` |
| MF-5.4 | average temperature, maximum light level | Backend, Web | `/dashboard/timeseries` | TESTED | scenario 7 | passed | `e2e_scenarios.json` |
| MF-5.5 | viewing connection loss scenarios | Web | `/analytics`, `/events` | TESTED | scenarios 2–3 | passed | `e2e_scenarios.json` |
| D-1 | sign-in, roles, permissions | Backend, Web | `security.py`, `/roles` | TESTED | pytest, scenario 5 | passed | `e2e_scenarios.json` |
| D-2 | users, settings, audit | Backend, Web | `/admin/*`, `/users`, `/settings`, `/audit` | TESTED | pytest, Playwright | passed | `web_browser_tests.txt` |
| D-3 | Docker Compose, volume, network, health checks | Deployment | `docker-compose.yml`, `Dockerfile`, `web/Dockerfile` | TESTED | startup, `down`/`up` | passed | [TESTING.md](TESTING.md), section 3 |
| D-4 | `/health`, `/ready`, logs, shutdown | Backend | `health_service.py`, `logging.py` | TESTED | pytest, stopping services | passed | `pytest_sqlite.txt` |
| D-5 | backup and restore | Deployment | `scripts/db_backup.ps1`, `db_restore.ps1` | TESTED | restore to a new database | passed | [TESTING.md](TESTING.md), section 3 |
| D-6 | secrets outside the repository | Deployment | `.env.example`, `init_env.py`, `.dockerignore` | TESTED | pytest, Git check | passed | `pytest_sqlite.txt` |
| D-7 | APK build | Android | `android/app` | IMPLEMENTED | Gradle, Lint, signature check | APK built; version 1.1.0 not verified on a phone | `android_app_build.txt` |
| D-8 | flashing and node operation after Lab 5 | ESP32 | `iot-client/` | HARDWARE VERIFICATION REQUIRED | build, run on the board | flashed; 24 of 24 messages acknowledged, passwords masked; checks H2–H4 remain | [TESTING.md](TESTING.md), section 5 |
| F-1 | Bundle Protocol, many nodes, Edge AI | – | – | OUT OF SCOPE | – | later versions according to Lab 1 | – |
