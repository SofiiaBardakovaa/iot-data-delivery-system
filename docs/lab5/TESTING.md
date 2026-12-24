# Testing

The checks were performed on 24.12.2026 on Windows 11, Docker Engine 29.9.3. The logs are stored in [`evidence/`](evidence/).

**What is simulated.** Scenarios 1–5 and 7 were run by a Python client that repeats the delivery rules of the firmware. In
scenario 6 the radio channel is replaced by a text channel between the Kotlin client and a simulator built from the C++
firmware code. The server and PostgreSQL are real in both cases. A physical ESP32, sensors and a phone were **not used** in them; checks on the board are in section 5.

## 1. Automated tests

| Suite | Result | Log |
|---|---|---|
| Backend, SQLite | 48 passed, 4 skipped (PostgreSQL required) | `pytest_sqlite.txt` |
| Backend, concurrent requests, PostgreSQL 16 | 4 of 4 | `pytest_postgresql.txt` |
| Firmware, logic on a computer | 56 of 56, including 12 for the BLE protocol | `firmware_native_tests.txt` |
| Firmware build `esp32dev` | successful, flash 80.2 %, RAM 14.7 % | `firmware_builds.txt` |
| Firmware build `esp32dev_ble` | successful, flash 96.9 %, RAM 17.5 % | `firmware_builds.txt` |
| Web client, unit | 13 of 13 | `web_unit_tests.txt` |
| Web client, browser (Playwright, Edge) | 8 of 8 | `web_browser_tests.txt` |
| Web client, production build | successful | `web_build.txt` |
| Android `:core` together with the ESP32 simulator | 30 of 30 | `android_core_tests.txt` |
| Android `:app`, scanner layout on 10 screen sizes | 2 of 2 | `android_app_build.txt` |
| Android `:app`, debug APK build | successful (compilation, not a device check) | `android_app_build.txt` |
| Android `:app`, Lint | 0 errors, 6 warnings | `android_app_build.txt` |
| Android `:app`, Room and account storage tests on a device | compiled, **not run**: a phone or emulator is required | `android_app_build.txt` |

The four tests skipped on SQLite are the same ones that passed on PostgreSQL.

## 2. End-to-end scenarios

Precondition for all: the isolated stack is running and an administrator exists.

| ID | Name | Preconditions | Steps | Expected result | Actual result | Status | Evidence |
|---|---|---|---|---|---|---|---|
| 1 | Normal delivery | device registered | measure 20 times, send, acknowledge | all data on the server with ACK | 20 of 20 acknowledged, queue empty | passed (simulated client) | `e2e_scenarios.json` |
| 2 | Connection loss | 3 messages delivered | stop the `api` container, measure 12 times, 5 attempts, “reboot” | data in the local queue, pauses grow | 12 records kept, UIDs unchanged, pauses grow | passed (simulated client) | `e2e_scenarios.json` |
| 3 | Recovery | queue from scenario 2 | start `api`, send the queue | everything delivered without duplicates | 15 of 15 on the server, all with ACK | passed (simulated client) | `e2e_scenarios.json` |
| 4 | Retransmission | a proxy that introduces failures | dropped connection, timeout after the write, two HTTP 503; 10 parallel POSTs; repeated ACK | no duplicate records | 4 retries, 1 duplicate recognized, 10 POSTs created 1 record, repeated ACK is safe | passed (simulated client) | `e2e_scenarios.json` |
| 5 | Administration | administrator signed in | create a user, change the role, block, change a setting | actions completed and audited, no excess permissions | viewer gets 403, the old token of the blocked user is rejected, 5 audit entries without the password | passed | `e2e_scenarios.json`, `web_browser_tests.txt` |
| 6 | Android Data Mule | 25 records in the ESP32 simulator queue | read, attempt without Internet, lost response, retry, repeated visit | data on the server, the ESP32 frees the queue only after the acknowledgement | 25 synchronized, 10 of them recognized as duplicates, the ESP32 queue is empty after the second visit | passed (simulated radio channel) | `android_core_tests.txt` |
| 7 | Analytics and LLM | 3 measurements with known values | compare the aggregates, request an explanation without a provider | aggregates are correct, the LLM error does not affect the system | 23.0 °C and 300 lx; the LLM request has the `failed` status, the system works | passed (simulated client) | `e2e_scenarios.json` |

The response of a real LLM provider was not tested in Lab 5; its handling is covered by `tests/test_llm_analysis.py` with
a substituted provider.

## 3. Deployment checks

| Check | Result |
|---|---|
| `docker compose up -d --build --wait` on an empty volume | all three services `healthy`, migrations up to `0004` |
| `down`, then `up` | 13 devices, 261 messages, 543 attempts: unchanged |
| backup and restore to a new database | the counts matched; a repeated restore to an existing database is rejected |
| `docker compose stop api` | 1.4 s, exit code 0 |
| `db` stopped | `/ready` = 503, and 200 again after the database starts |
| `api` stopped | the web client opens, API requests receive 502 |
| computer address in the network | `:13000` and `:18000` respond, the PostgreSQL port is not reachable (checked from the same computer) |
| container users | `api` is 10001, `web` is 101 |
| main database `lab1` before and after the update | 5 devices, 284 messages, 567 attempts, 64 events: unchanged |

## 4. Errors found and fixed

| Error | Fix |
|---|---|
| parallel copies of one message received 409 because of the same attempt number | message row locking; the test fails without the fix and passes with it |
| `collected_at` without a time zone caused 500 | 422 response |
| the 422 response returned the submitted password | the `input` field was removed |
| the ESP32 console echoed `config set wifi_pass …` and `device_pass …` in plain text; the server response to a failed sign-in was printed unprocessed | masking in the command echo and error messages; 6 tests in `test_config_sensors`; confirmed on the board by the user on 24.12.2026 |
| the QR scanner opened sideways and off-centre on a Xiaomi 13 (the library screen is locked to landscape and ignores the system bars) | own full-screen scanner; 2 layout tests; the scanner of version 1.1.0 is not yet verified on the phone |
| the application showed the server form on every start | sign-in once, encrypted storage, sign-out; 11 tests in `AccountTest` |
| the `api` container kept restarting on an old image | rebuild |

## 5. Hardware checks (HARDWARE VERIFICATION REQUIRED)

The `lab1` database holds 279 acknowledged messages from the physical node `ESP32-NODE-67` dated 21 and 23.12.2026, so
delivery over Wi-Fi worked earlier.

On 24.12.2026 the user uploaded the Lab 5 firmware to this board. The user confirmed that the Serial Monitor shows passwords
as `********`. Between 02:44 and 02:49 local time the database received 24 messages from the board: all 24 have unique UIDs
and an ACK. Records buffered during a short connection gap arrived up to 21 s late, and one retransmission was recognized as
a duplicate. This was a four-minute run, so it does not replace checks H2–H4.

| ID | Action | Expected result | Result |
|---|---|---|---|
| H1 | flash `esp32dev`, check `status` | the queue is kept, the node is online | partly: firmware uploaded, node online, 24 of 24 messages acknowledged; keeping a non-empty queue during flashing was not checked |
| H2 | switch to offline for 2 min, switch back | the queue is sent without duplicates | not performed |
| H3 | press EN while offline | the queue is kept | not performed |
| H4 | observe the BH1750 for at least 10 min | stable readings; the sensor connection was intermittent before | not performed |
| H0 | install the APK on a phone and open it; run `:app:connectedDebugAndroidTest` | the application works, the device tests pass | partly: version 1.0.0 was opened on a Xiaomi 13 by the user; version 1.1.0 was installed on it on 24.12.2026, starts and shows the sign-in screen ([screenshot](screenshots/android_sign_in.png)), and the phone reaches the server; signing in, scanning and the device tests not performed |
| H5 | flash `esp32dev_ble`, find the service with a phone | the device is visible, INFO contains the correct UID | not performed |
| H6 | read the queue with the application, break the connection midway, repeat | all records on the phone without duplicates | not performed |
| H7 | send to the server, repeat the visit | the ESP32 queue has become shorter | not performed |
| H8 | Wi-Fi and BLE together for 30 min | no reboots, stable memory headroom | not performed |

## 6. How to repeat

```powershell
python -m pytest -q
```

The concurrency tests need a **separate** empty database with migrations whose name contains `test`. Run them on their
own: with `TEST_DATABASE_URL` set, the other tests drop all tables in that database.

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://<user>:<password>@127.0.0.1:15432/iot_concurrency_test"; python -m pytest tests/test_concurrency.py -q
```

```powershell
npm --prefix web ci; npm --prefix web test
```

Browser tests and end-to-end scenarios create data, so run them only on the isolated stack
([DEPLOYMENT.md](DEPLOYMENT.md), section 6). They need the variables `INITIAL_ADMIN_USERNAME`, `INITIAL_ADMIN_PASSWORD`,
`DEMO_VIEWER_PASSWORD` and `WEB_URL`.

```powershell
npm --prefix web run e2e
```

```powershell
python scripts/e2e_scenarios.py --api http://127.0.0.1:18000/api/v1 --api-container iotlab5e2e-api-1 --out docs/lab5/evidence
```

```powershell
docker build -f android/test.Dockerfile -t iot-mule-core-test .; docker run --rm iot-mule-core-test
```

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe" test -d iot-client -e native
```

The last command needs the `g++` compiler in `PATH`.
