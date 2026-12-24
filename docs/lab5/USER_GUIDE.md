<!-- title-page
Kharkiv National University of Radio Electronics
Department of Software Engineering
|
USER GUIDE
for Laboratory Work No. 5
Course “Code Analysis and Refactoring”
|
IoT Data Delivery Control System
for Intermittent Communication Channels
|
>Author: student of group PZPI-24-2
>Sofiia Bardakova
|
Kharkiv 2026
-->

# Quick start: what to do when I open the project on another day

This page is for the case when everything is already installed and the system has been started at least once. The first start on a new computer is described in sections 2 and 3.

All commands are entered in **PowerShell 7** from the project root folder unless stated otherwise:

```powershell
cd D:\university\3_course_1st_semester\AtRK\lab1
```

1. **Start Docker Desktop** and wait for “Engine running”. Check (it must print a version number):

```powershell
docker info --format '{{.ServerVersion}}'
```

2. **Start the system** (existing data is kept):

```powershell
docker compose up -d --wait
```

3. **Check readiness.** You should see `ready : True` and `database : connected`:

```powershell
Invoke-RestMethod http://localhost:3000/ready
```

4. **Open Swagger:** <http://localhost:8000/docs>.
5. **Open the web client:** <http://localhost:3000> and sign in with your administrator account.
6. **Connect the ESP32** with a USB cable that carries data and find the port number:

```powershell
$pio = "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe"
```

```powershell
& $pio device list
```

7. **Open the serial monitor** (use your port instead of `COM5`; exit with Ctrl+C) and type `status`:

```powershell
& $pio device monitor -d iot-client -e esp32dev -p COM5
```

8. **Run the quick tests** (about half a minute, they do not touch the database):

```powershell
.venv\Scripts\python.exe -m pytest -q
```

9. **Shut down safely:** close the serial monitor (Ctrl+C), disconnect the ESP32, stop the containers. The data stays in the Docker volume:

```powershell
docker compose stop
```

> Never add `-v` to `docker compose down` in the main system: this option deletes the database.

# 1 How the system and this guide are organized

## 1.1 Components

Table: System components

| Component | Folder | Where it runs | Address |
|---|---|---|---|
| PostgreSQL 16, service `db` | – | Docker | `127.0.0.1:5432` |
| FastAPI backend, service `api` | `app/` | Docker | `http://localhost:8000` |
| Web client and nginx, service `web` | `web/` | Docker | `http://localhost:3000` |
| IoT client | `iot-client/` | ESP32 board | sends data to `http://<computer IP>:8000/api/v1` |
| Android Data Mule application | `android/` | phone | sends data to the same address |

Data takes this path: sensors → LittleFS queue on the ESP32 → `POST /telemetry` → PostgreSQL → acknowledgement (ACK) → removal from the queue → web client. If there is no network, the records wait in LittleFS. This is Store-and-Forward.

![System architecture](diagrams/en/01_architecture.png)

## 1.2 Main system and test stack

Two independent copies of the system with separate databases can run on one computer at the same time.

Table: Two copies of the system

| | Main system | Test stack |
|---|---|---|
| Compose project | `lab1` | `iotlab5e2e` |
| Web client | `http://localhost:3000` | `http://localhost:13000` |
| API and Swagger | `http://localhost:8000/docs` | `http://localhost:18000/docs` |
| PostgreSQL | 5432 | 15432 |
| Settings file | `.env` | `test.env` |
| Purpose | real ESP32 data | learning, tests, experiments |

**Rule:** do everything that creates trial data (practice requests in Swagger, browser and end-to-end tests) on the test stack. Subsection 3.7 describes how to start it.

## 1.3 Markers

Table: Meaning of the markers

| Marker | Meaning |
|---|---|
| **[read-only]** | the command changes nothing |
| **[changes]** | adds or changes data or program state, does not delete what exists |
| **[DANGEROUS]** | deletes data; not needed for normal work |
| **[hardware]** | requires a physical ESP32 board or a phone |
| **[not verified]** | implemented but not tried on real hardware |

Replace text in angle brackets, for example `<password>`, with your own value, including the brackets. This guide contains no passwords.

> Long commands wrap to the next line in the PDF. Copy them from `USER_GUIDE.md` or `USER_GUIDE.txt`, where every command takes one line.

# 2 Preparing the computer

## 2.1 Required programs

Table: Programs for Windows

| Program | Purpose | Required version | Verified with | Check |
|---|---|---|---|---|
| Docker Desktop | server, database, web client, some of the tests | Compose v2 or newer | Engine 29.9.3, Compose 5.7.0 | `docker --version`, `docker compose version` |
| PowerShell 7 | running commands | 7 | 7.6 | `$PSVersionTable.PSVersion` |
| Python | creating `.env`, tests | 3.11 or newer | 3.13.5 | `python --version` |
| Node.js | web client tests | 22.12+ | 26.13.0 | `node --version` |
| Git | working with the repository | any recent | 2.55 | `git --version` |
| VS Code with the PlatformIO IDE extension | firmware | any recent | PlatformIO Core 6.2.0 | see 6.1 |
| Java (JDK) | Android build | compatible with Gradle 9.6.1 | 27 | `java -version` |
| Android SDK | Android build | platform 37, build-tools 36.0.0 | the same | see 7.1 |
| Microsoft Edge | browser tests | any recent | installed in Windows | open Edge |

Docker Desktop, PowerShell and Python are enough to run only the server and the web client.

## 2.2 Opening the project

1. In VS Code, open the menu File → Open Folder and choose `D:\university\3_course_1st_semester\AtRK\lab1`.
2. Open a terminal: Terminal → New Terminal. It opens in the root folder straight away.
3. Make sure the folder is correct **[read-only]**. Both answers must be `True`:

```powershell
Test-Path docker-compose.yml
```

```powershell
Test-Path iot-client\platformio.ini
```

For firmware work it is convenient to open the `iot-client` folder in a separate VS Code window: PlatformIO looks for `platformio.ini` in the root of the open folder.

## 2.3 Python environment for the tests

If the `.venv` folder already exists, skip this step. Otherwise **[changes]**:

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 2.4 Settings files

Table: Settings files. All of them are excluded from Git

| File | Needed for | How it appears |
|---|---|---|
| `.env` | the main system | `python scripts/init_env.py` |
| `test.env` | the test stack | `python scripts/init_env.py test.env` |
| `iot-client/include/secrets.h` | initial ESP32 settings | copy of `secrets.example.h` |
| `android/local.properties` | the Android SDK path | Android Studio or manually |

Create or check `.env` **[changes]**. The command does not change existing values, it only adds missing secrets:

```powershell
python scripts/init_env.py
```

Expected for a new file: `Created .env; generated: POSTGRES_PASSWORD, JWT_SECRET_KEY`. If the file already existed, the line starts with `Checked`.

Table: Main `.env` variables

| Variable | Default | Explanation |
|---|---|---|
| `POSTGRES_PASSWORD` | random | required; applies only when the database volume is created for the **first** time |
| `JWT_SECRET_KEY` | random | required, at least 32 characters |
| `API_PORT` | 8000 | API and Swagger port |
| `WEB_PORT` | 3000 | web client port |
| `POSTGRES_PORT` | 5432 | database port, open only to this computer |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | 60 | session length in minutes |
| `LLM_PROVIDER_URL`, `LLM_MODEL_NAME`, `LLM_API_KEY` | empty | optional delay explanations by a language model |

The full list is in [CONFIGURATION.md](CONFIGURATION.md).

> Do not show the contents of `.env`, `test.env` or `secrets.h` in screenshots or video. Do not change `POSTGRES_PASSWORD` in `.env` after the database has been created: the server will no longer be able to connect to it.

## 2.5 Checking Docker and the ports

1. Start Docker Desktop.
2. Check that the engine is running **[read-only]**. The expected result is a version number, for example `29.9.3`:

```powershell
docker info --format '{{.ServerVersion}}'
```

3. Check the ports before the first start **[read-only]**:

```powershell
Get-NetTCPConnection -State Listen -LocalPort 3000,8000,5432 -ErrorAction SilentlyContinue | Select-Object LocalPort,OwningProcess
```

An empty answer means the ports are free. If there are lines, find out which program it is (use the `OwningProcess` value instead of `1234`):

```powershell
Get-Process -Id 1234
```

`com.docker.backend` or `wslrelay` is Docker, so the system is probably already running. If another program holds the port, close it or change `WEB_PORT`, `API_PORT` or `POSTGRES_PORT` in `.env` and start again. After changing `API_PORT`, also set the new address in the ESP32 and Android.

# 3 Starting the system

The working folder for all commands in this section is the project root.

## 3.1 First start or start after a code change

**[changes]** Builds the images, starts the services and waits until they are healthy:

```powershell
docker compose up -d --build --wait
```

Compose keeps the order by itself:

1. `db` – PostgreSQL.
2. `api` – once the database is ready, runs the migrations (`alembic upgrade head`) and then starts FastAPI.
3. `web` – once the API is ready, starts nginx with the web client.

There is no need to start the migrations, FastAPI, the web client or nginx separately. The first build needs the Internet.

## 3.2 Checking the status

**[read-only]**

```powershell
docker compose ps
```

The STATUS column must show `healthy` for the three services:

```
NAME         SERVICE   STATUS                    PORTS
lab1-api-1   api       Up 11 seconds (healthy)   0.0.0.0:8000->8000/tcp
lab1-db-1    db        Up 17 seconds (healthy)   127.0.0.1:5432->5432/tcp
lab1-web-1   web       Up 5 seconds (healthy)    0.0.0.0:3000->8080/tcp
```

```powershell
Invoke-RestMethod http://localhost:3000/ready
```

```
ready             : True
database          : connected
schema_revision   : 0004_global_message_uid
expected_revision : 0004_global_message_uid
version           : 1.0.0
environment       : production
```

Identical `schema_revision` and `expected_revision` values mean that all migrations have been applied.

## 3.3 First administrator

Needed **only for a new empty database**. The main system already has an administrator.

```powershell
docker compose exec api python -m scripts.create_admin
```

The program asks for a username, email, full name and, twice, a password (at least 8 characters). The password is not displayed while typing. Expected: `Administrator '...' created successfully`. The system has no default password.

## 3.4 Logs

**[read-only]** The last 50 lines of the API:

```powershell
docker compose logs --tail 50 api
```

Following in real time (exit with Ctrl+C, the service keeps running):

```powershell
docker compose logs -f api
```

You can use `db` or `web` instead of `api`.

## 3.5 Stopping, starting, rebuilding

Table: Managing the containers

| Action | Command | Data |
|---|---|---|
| stop | `docker compose stop` | kept |
| start again | `docker compose up -d --wait` | kept |
| restart only the API | `docker compose restart api` | kept |
| apply changes in `.env` | `docker compose up -d --wait` | kept |
| rebuild after a code change in `app/` | `docker compose up -d --build --wait api` | kept |
| rebuild after a code change in `web/` | `docker compose up -d --build --wait web` | kept |
| remove the containers but not the data | `docker compose down` | kept in the `lab1_postgres_data` volume |
| **[DANGEROUS]** | `docker compose down -v` | **database deleted** |

`docker compose restart` does not see changes in `.env`: they need the `up` command.

## 3.6 Web client development mode (optional)

For viewing interface changes without rebuilding the image. The API must be running on port 8000.

```powershell
npm --prefix web ci
```

```powershell
npm --prefix web run dev
```

Open the address printed by Vite (usually `http://localhost:5173`). Exit with Ctrl+C.

## 3.7 Test stack

A separate copy of the system with an empty database. The main system can run at the same time.

1. Create the settings:

```powershell
python scripts/init_env.py test.env
```

2. Replace the ports:

```powershell
(Get-Content test.env) -replace '^API_PORT=.*','API_PORT=18000' -replace '^WEB_PORT=.*','WEB_PORT=13000' -replace '^POSTGRES_PORT=.*','POSTGRES_PORT=15432' | Set-Content test.env
```

3. Start the stack:

```powershell
docker compose -p iotlab5e2e --env-file test.env up -d --build --wait
```

4. Generate the passwords of the test accounts. They exist only in this PowerShell window, so do not close it until you finish working with the stack:

```powershell
$env:INITIAL_ADMIN_USERNAME = 'e2e-admin'
$env:INITIAL_ADMIN_EMAIL = 'e2e-admin@example.test'
$env:INITIAL_ADMIN_PASSWORD = [guid]::NewGuid().ToString('N')
$env:DEMO_OPERATOR_PASSWORD = [guid]::NewGuid().ToString('N')
$env:DEMO_VIEWER_PASSWORD = [guid]::NewGuid().ToString('N')
```

5. Create the accounts:

```powershell
docker compose -p iotlab5e2e --env-file test.env exec -e INITIAL_ADMIN_USERNAME -e INITIAL_ADMIN_EMAIL -e INITIAL_ADMIN_PASSWORD -e DEMO_OPERATOR_PASSWORD -e DEMO_VIEWER_PASSWORD api python -m scripts.bootstrap_accounts
```

```
Administrator 'e2e-admin' created.
Demonstration account 'demo-operator' created.
Demonstration account 'demo-viewer' created.
```

6. To sign in through the browser, copy the required password to the clipboard without showing it on the screen:

```powershell
$env:INITIAL_ADMIN_PASSWORD | Set-Clipboard
```

7. Add simulated measurements so that the charts are not empty:

```powershell
python scripts/seed_simulated_telemetry.py --api http://127.0.0.1:18000/api/v1
```

Expected: `SIM-GREENHOUSE: 90 simulated measurements sent` and `SIM-LAB: 60 simulated measurements sent`. The script refuses to work if it finds non-simulated devices on the server, so it will not clutter the main database.

Stop the stack and keep its data:

```powershell
docker compose -p iotlab5e2e --env-file test.env stop
```

**[DANGEROUS, test stack only]** Delete the stack completely, together with its database. Check that the command contains `-p iotlab5e2e`:

```powershell
docker compose -p iotlab5e2e --env-file test.env down -v
```

> If you delete `test.env` but keep the stack volume, the new password will not match the old database. Delete the file only after the stack has been completely removed.

# 4 Backend and Swagger

The examples below were obtained from the real server on the test stack. Run them at `http://localhost:18000/docs`. They also work in the main system (`http://localhost:8000/docs`) but add trial records to the real database. GET requests are safe everywhere.

The Swagger page loads its styling from cdn.jsdelivr.net. Without the Internet it is blank, although the API works.

![Swagger page](screenshots/swagger_overview.png)

## 4.1 Signing in and obtaining a JWT

1. Find `POST /api/v1/auth/login`, click the row, then **Try it out**.
2. Enter the request body:

```json
{
  "username": "e2e-admin",
  "password": "<password>"
}
```

3. Click **Execute**. The response code is 200:

```json
{
  "access_token": "<long JWT string>",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": { "username": "e2e-admin", "role": "admin", "status": "active" }
}
```

4. Copy the `access_token` value **without the quotes**.
5. At the top of the page click **Authorize**, paste the token into the Value field and click **Authorize**, then **Close**. There is no need to type the word `Bearer`.
6. Check: `GET /api/v1/auth/me` → Try it out → Execute. The response is 200 with your name and role.

The token is valid for 60 minutes. After that, requests return 401: sign in again and replace the token (Authorize → Logout → paste the new one).

![Sign-in request in Swagger](screenshots/swagger_login.png)

![Swagger authorization window](screenshots/swagger_authorize.png)

## 4.2 Roles

Table: Response codes for each role, verified with requests on the test stack

| Action | admin | operator | viewer | device | no token |
|---|---|---|---|---|---|
| viewing devices, telemetry, dashboard | yes | yes | yes | 403 | 401 |
| viewing synchronization sessions | yes | yes | yes | own only | 401 |
| sending telemetry, ACK, events, sessions | yes | yes | 403 | own device only | 401 |
| changing the device status, LLM explanations | yes | yes | 403 | 403 | 401 |
| creating, editing, deactivating devices | yes | 403 | 403 | 403 | 401 |
| users, settings, audit | yes | 403 | 403 | 403 | 401 |

To show access control: sign in as `demo-viewer` (the password is in `$env:DEMO_VIEWER_PASSWORD`), authorize with that token and run `GET /api/v1/admin/users`. The response is 403 `Role 'viewer' is not permitted to perform this operation.` Click Authorize → Logout and repeat the request to get 401 `Authentication required. Provide a Bearer access token.`

## 4.3 Devices

**Registration.** `POST /api/v1/devices`, role admin.

```json
{
  "device_uid": "DEMO-01",
  "name": "Demo node",
  "description": "Manual API demo"
}
```

The response is 201. Copy the `id`, it is needed later as `device_id`:

```json
{
  "id": "caeb6b02-396f-4a48-8c36-b5613e46ae20",
  "device_uid": "DEMO-01",
  "name": "Demo node",
  "device_type": "esp32",
  "status": "active",
  "is_deleted": false,
  "last_seen_at": null
}
```

Registering the same UID again gives 409 `Device with device_uid 'DEMO-01' is already registered.` This demonstrates that identifiers are unique.

Table: Other device operations

| Method and path (after `/api/v1`) | Role | Body | Result | What it demonstrates |
|---|---|---|---|---|
| GET `/devices` | admin, operator, viewer | – | 200, `items`, `total` | list from the database |
| GET `/devices/{device_id}` | admin, operator, viewer | – | 200 or 404 | device data |
| PUT `/devices/{device_id}` | admin | `{"name": "New name"}` | 200 | editing |
| PATCH `/admin/devices/{device_id}/status` | admin, operator | `{"status": "maintenance", "reason": "demo"}` | 200 | status change with audit |
| DELETE `/devices/{device_id}` | admin | – | device deactivated | the history is not deleted |
| GET `/devices/{device_id}/telemetry` | admin, operator, viewer | – | 200 | device measurements |
| GET `/devices/{device_id}/delivery-status` | admin, operator, viewer | – | 200, counts and delay | delivery summary |
| POST `/devices/{device_id}/events` | admin, operator, device | below | 201 | recording a disconnection |
| GET `/devices/{device_id}/events` | admin, operator, viewer | – | 200 | connection history |

Event body:

```json
{
  "event_type": "disconnected",
  "occurred_at": "2026-12-24T10:00:00Z",
  "description": "demo"
}
```

## 4.4 Telemetry, duplicates, ACK

**Step 1. Send a measurement.** `POST /api/v1/telemetry`, roles admin, operator, device. The `collected_at` time must include a time zone (`Z` is UTC); use the current time.

```json
{
  "message_uid": "DEMO-MSG-001",
  "device_uid": "DEMO-01",
  "temperature": 23.5,
  "light_level": 310,
  "priority": "normal",
  "source": "esp32_direct",
  "collected_at": "2026-12-24T10:00:00Z"
}
```

The response is 201; the main fields are shown. Copy `telemetry.id`:

```json
{
  "status": "accepted",
  "is_duplicate": false,
  "message": "Telemetry message accepted and stored.",
  "telemetry": {
    "id": "2599c886-1ca9-4e08-a06b-13f885e836d8",
    "message_uid": "DEMO-MSG-001",
    "delivery_status": "received",
    "acknowledged_at": null
  }
}
```

**Step 2. Repeat the same request.** Click Execute again. Code 200, `"status": "duplicate"`, `"is_duplicate": true`, the same `id`. A retransmission does not create a second record.

**Step 3. Acknowledge.** `POST /api/v1/telemetry/{message_id}/ack`, the same roles. Paste the copied `id` into `message_id`, body `{"note": "manual"}`. The response is 200: `"already_acknowledged": false`, and `delivery_status` becomes `acknowledged`. A repeated call gives `"already_acknowledged": true`: an ACK can be safely repeated.

**Step 4. View the attempts.** `GET /api/v1/telemetry/{message_id}/attempts`, roles admin, operator, viewer. The response is 200 with three attempts:

```json
{
  "items": [
    { "attempt_number": 1, "result": "accepted" },
    { "attempt_number": 2, "result": "duplicate" },
    { "attempt_number": 3, "result": "acknowledged", "error_description": "manual" }
  ],
  "total": 3
}
```

**Step 5. Find it in the database through the API.** `GET /api/v1/telemetry`, parameter `message_uid` = `DEMO-MSG-001`. Response: `"total": 1`.

Table: Error checks

| What to change in the request from step 1 | Code | Message |
|---|---|---|
| new `message_uid`, `temperature` = 999 | 422 | `Input should be less than or equal to 125` |
| new `message_uid`, `device_uid` = `NOPE-1` | 404 | `Unknown device 'NOPE-1'. Register the device before sending telemetry.` |
| `collected_at` without `Z` | 422 | a time zone is required |

Allowed ranges: temperature from −50 to 125, light level from 0 to 100000, priorities `low`, `normal`, `high`, `critical`, sources `esp32_direct`, `android_sync`.

**Batch.** `POST /api/v1/telemetry/batch`, the same roles, body `{"messages": [ ... ]}` with objects as in step 1. The 200 response contains `total_submitted`, `accepted_count`, `duplicate_count`, `rejected_count` and the result of every record. An invalid record does not affect the others.

## 4.5 Synchronization session

This is how the Data Mule phone transfers data. Roles admin, operator, device.

1. `POST /api/v1/sync/sessions` → 201, `"status": "in_progress"`. Copy the `id`:

```json
{
  "device_uid": "DEMO-01",
  "client_identifier": "swagger-demo"
}
```

2. `POST /api/v1/sync/sessions/{session_id}/messages` → 200, `"accepted_count": 1`:

```json
{
  "messages": [
    {
      "message_uid": "DEMO-MSG-010",
      "device_uid": "DEMO-01",
      "temperature": 23.5,
      "light_level": 310,
      "source": "android_sync",
      "collected_at": "2026-12-24T10:00:00Z"
    }
  ]
}
```

3. `POST /api/v1/sync/sessions/{session_id}/complete`, body `{"status": "completed"}` → 200, `messages_received` and `messages_synchronized` equal 1.
4. `GET /api/v1/sync/sessions` → the session is in the list. The viewer role can also view it.

## 4.6 Dashboard, analytics, administration

Table: Read-only requests

| Path (after `/api/v1`), method GET | Role | What it returns |
|---|---|---|
| `/dashboard/overview` | admin, operator, viewer | number of devices, messages by status, attempts |
| `/dashboard/queues` | admin, operator, viewer | messages without an ACK by priority and device |
| `/dashboard/statistics` | admin, operator, viewer | minimum, maximum, averages, delay |
| `/dashboard/connectivity` | admin, operator, viewer | channel status of each device |
| `/dashboard/timeseries` | admin, operator, viewer | points for the charts |
| `/dashboard/events`, `/dashboard/attempts` | admin, operator, viewer | overall lists of events and attempts |
| `/dashboard/devices/{device_id}` | admin, operator, viewer | device summary |
| `/analytics/delay-explanations` | admin, operator | explanations created earlier |
| `/admin/devices` | admin, operator | administrative device list |
| `/admin/users`, `/admin/settings`, `/admin/audit-logs` | admin | users, settings, action log |

`GET /health` and `GET /ready` (without `/api/v1`) are available without signing in.

**Delay explanations.** `POST /api/v1/analytics/delay-explanations`, roles admin, operator:

```json
{
  "device_id": "<device id>",
  "period_from": "2026-12-24T09:00:00Z",
  "period_to": "2026-12-24T11:00:00Z"
}
```

Without a configured model the request returns 200 but `"status": "failed"` and `LLM is not configured. Set LLM_PROVIDER_URL and LLM_MODEL_NAME.` This is correct behaviour: the rest of the system does not depend on the LLM. [LLM_ANALYSIS.md](../LLM_ANALYSIS.md) describes how to connect a model. The model's answer is an assumption, not an established cause. Operation with a real model in Lab 5 is **[not verified]**.

**User.** `POST /api/v1/admin/users`, role admin, response 201 (the response contains no password):

```json
{
  "username": "demo-user",
  "email": "demo-user@example.test",
  "password": "<at least 8 characters>",
  "role": "viewer"
}
```

For the `device` role, add the `"device_id"` field. `PATCH /admin/users/{user_id}/role` changes the role and `PATCH /admin/users/{user_id}/status` changes the status. The last active administrator cannot be demoted or blocked (409).

# 5 Web client

## 5.1 Signing in

1. Open `http://localhost:3000` (main system) or `http://localhost:13000` (test stack).
2. Enter the username and password and click “Sign in”. The “Overview” page opens.
3. With a wrong password you see “Incorrect username or password.”
4. Leave with the “Sign out” button. The session also ends when the tab is closed or after 60 minutes: “Your session has ended. Please sign in again.”

Accounts with the device role are not admitted to the web client: they are intended for the ESP32.

![“Overview” page, simulated data](screenshots/web_dashboard.png)

## 5.2 All pages

Table: Web client pages

| Menu, address | What it shows | What to click | How to check |
|---|---|---|---|
| Overview, `/` | tiles with counts, channel status, charts | select a period | the number of messages matches the SQL query in 5.3 |
| Devices, `/devices` | list of nodes, status, last activity | “Add device”, “Status”, “Edit”, “Deactivate”, “Show deactivated” | the new row appears in `GET /devices` |
| Device details, `/devices/:id` | delivery summary, charts, events | click the device UID in the list | the numbers match `GET /devices/{id}/delivery-status` |
| Telemetry, `/telemetry` | measurements, time, delivery status | filters by device, status, `message_uid` | find a `message_uid` from the ESP32 serial monitor |
| Analytics, `/analytics` | temperature, light level, delays, LLM section | device, period, “Explain delays” | the averages match `GET /dashboard/statistics` |
| Delivery history, `/delivery` | message path from measurement to ACK | “View” | “Message path” opens with the attempts |
| Delivery attempts, `/attempts` | every attempt and its result | “Retransmissions only” | the duplicate from 4.4 is in the list |
| Connection events, `/events` | connections, disconnections, synchronizations | filters | new events appear after the ESP32 has been offline |
| Synchronization sessions, `/sync` | transfers through the Data Mule | filters | the session from 4.5 is in the list |
| Users, `/users` | accounts | “Add user”, “Role”, “Block”, “Activate” | the action is in the audit log |
| Roles and permissions, `/roles` | permission matrix | view only | matches the table in 4.2 |
| Settings, `/settings` | thresholds and limits | “Change” | the new value remains after F5 |
| Audit log, `/audit` | who changed what and when | expand an entry | the sign-in and latest actions are visible |
| System status, `/system` | readiness of the API, database, migrations | – | matches `/ready` |

The pages refresh by themselves every 10 seconds, “System status” every 5 seconds. Channel statuses: “Online”, “Not responding”, “Offline”, “Never connected”. The silence threshold is set by the `offline_warning_threshold_minutes` parameter (15 minutes).

The `log_level` and `llm_analytics_enabled` parameters on the “Settings” page are informational only: changing them does not switch server behaviour.

![Delivery history, simulated data](screenshots/web_delivery.png)

## 5.3 How to prove that the data is real

1. Open “Overview” and note the number on the “Messages” tile.
2. Query the database **[read-only]**; the number must match:

```powershell
docker compose exec -e PGOPTIONS="-c default_transaction_read_only=on" db psql -U iot_user -d iot_delivery_db -c "SELECT count(*) FROM telemetry_messages;"
```

3. Press F12 → Network and refresh the page. You can see requests to `/api/v1/dashboard/...` with code 200. The browser contacts nginx on port 3000, which forwards `/api/` to the `api` service.

## 5.4 Errors and access restrictions

* **No permission.** On the test stack, sign in as `demo-viewer`. The menu has no “Users”, “Settings” or “Audit log”, and the devices page has no “Add device”. The server checks permissions regardless of the menu (see 4.2).
* **API unavailable.** On the test stack only, stop the API with the first command below. The page opens but shows “The API server is temporarily unavailable.” After the second command the data returns.

```powershell
docker compose -p iotlab5e2e --env-file test.env stop api
```

```powershell
docker compose -p iotlab5e2e --env-file test.env start api
```

# 6 ESP32

> The Lab 5 firmware was uploaded to the board on 24.12.2026: `ESP32-NODE-67` connected over Wi-Fi, the server acknowledged all 24 messages received in four minutes, and the Serial Monitor masks passwords. Still **[not verified]** with this version: a longer connection loss, a reboot with a non-empty queue (6.8), BH1750 stability (6.9) and BLE (7.5).

## 6.1 PlatformIO

1. In VS Code, open the `iot-client` folder and wait for PlatformIO to load.
2. The environment is selected in the bottom status bar: `env:esp32dev` or `env:esp32dev_ble`.
3. Buttons in the same bar: the check mark builds, the arrow uploads, the plug opens the serial monitor.

The same actions from the terminal. First, in every new PowerShell window:

```powershell
$pio = "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe"
```

```powershell
& $pio --version
```

Table: PlatformIO environments

| Environment | Purpose | Flash used |
|---|---|---|
| `esp32dev` | regular firmware, choose it for the main demonstration | 80.2 % |
| `esp32dev_ble` | the same with the BLE Data Mule | 96.9 % |
| `native` | logic tests on a computer, without a board | – |

## 6.2 Wiring

The board must be disconnected from USB while you change the wires.

Table: Connecting the sensors and the switch

| Part | Pin | ESP32 |
|---|---|---|
| DHT22 | VCC | 3.3V |
| DHT22 | DATA (OUT) | GPIO21 |
| DHT22 | GND | GND |
| BH1750 | VCC | 3.3V |
| BH1750 | SDA | GPIO17 |
| BH1750 | SCL | GPIO16 |
| BH1750 | GND | GND |
| BH1750 | ADDR | not connected, address 0x23 |
| Switch | white wire | GPIO4 |
| Switch | black wire | GND |
| Switch | two red wires | **do not connect** |

* Do not apply 5 V to the GPIO pins.
* The switch simulates network availability. It does not cut the board's power. Contact with GND (LOW) means “network available”.
* The switch has three mechanical positions. Use the `diag switch on` command to find out which of them close the contact.
* The program does not control any LED. Only the board's power indicator is lit, so check the state in the serial monitor.

The diagram and precautions are in [HARDWARE_CONNECTIONS.md](../lab4/HARDWARE_CONNECTIONS.md).

## 6.3 Building and uploading are different actions

**Building** turns the code into a file on the computer. No board is needed. A successful build does not prove that the board works.

```powershell
& $pio run -d iot-client -e esp32dev
```

```powershell
& $pio run -d iot-client -e esp32dev_ble
```

`[SUCCESS]` is expected. Result: `iot-client\.pio\build\esp32dev\firmware.bin`.

**Uploading [hardware]** writes this file to the board:

1. Connect the ESP32 and find the port. Look for a line whose description contains `CP210x` or `CH340`:

```powershell
& $pio device list
```

2. Close the serial monitor, because only one program can use the port.
3. Run this, replacing `COM5`:

```powershell
& $pio run -d iot-client -e esp32dev -t upload --upload-port COM5
```

4. If `Connecting.....` stays for a long time, hold the BOOT button until writing starts.

Uploading does not erase the LittleFS queue or the NVS settings.

> **[DANGEROUS]** Do not use `-t erase` (Erase Flash) or `-t uploadfs` (Upload Filesystem Image): they destroy the queue. Do not change the partition table.

## 6.4 Registering the board on the server

If `ESP32-NODE-67` is already configured, skip this step. For a **new** node (main system, **[changes]**), first check without creating anything:

```powershell
python iot-client/tools/provision_device.py --api http://127.0.0.1:8000/api/v1 --device-uid ESP32-NODE-68 --username esp32-node-68 --dry-run
```

Repeat without `--dry-run`. The script asks for the administrator credentials, creates the device and an account with the device role, and shows the password **once**. Save it for configuring the board.

## 6.5 Serial monitor and Wi-Fi settings

```powershell
& $pio device monitor -d iot-client -e esp32dev -p COM5
```

The speed is 115200. The text you type may not appear on the screen, but after Enter the board answers with the line `> command`. Exit with Ctrl+C. Press the EN button on the board to see the startup from the beginning.

Find the IP address of the computer **[read-only]**. You need the address of the Wi-Fi adapter, for example `192.168.0.10`:

```powershell
Get-NetIPAddress -AddressFamily IPv4 -PrefixOrigin Dhcp | Select-Object InterfaceAlias,IPAddress
```

In the serial monitor, enter one line at a time:

```
config set wifi_ssid <network name>
config set wifi_pass <network password>
config set api_url http://192.168.0.10:8000/api/v1
config set device_uid ESP32-NODE-67
config set device_user esp32-node-67
config set device_pass <device password>
config validate
config save
```

* `config validate` must answer `[CONFIG] valid`.
* Passwords are not printed anywhere: not in `config show`, not in the echo of the typed command and not in error messages. A sample is given below.
* Masking works only in the updated version (6.3); it was confirmed on the board on 24.12.2026. The previous firmware echoes the typed password in plain text, so on another board upload the new firmware first.
* Do not use `localhost` in `api_url`: for the board it means the board itself.
* The ESP32 connects only to 2.4 GHz Wi-Fi.
* If the board has already worked in this network, change only what has changed. Most often it is the computer's IP address.

What the board prints in response:

```
> config set wifi_ssid LabNet
[CONFIG] wifi_ssid = LabNet (not saved yet, use `config save`)
> config set wifi_pass ********
[CONFIG] wifi_pass = ******** (not saved yet, use `config save`)
> config set [unknown key and value hidden]
[CONFIG] error: unknown key (see `config show`)
> [unrecognized input hidden]
unknown command, type `help`
```

The first two pairs of lines are correct commands. The third is a mistake in the key name, for example `wifi_pas`. The last one is an unknown command. In the last two cases the text is hidden completely because it may contain a password: check the spelling and enter the command again. The values of other keys are shown as they are.

The file `iot-client/include/secrets.h` sets the same values for the first start. After `config save` the values from the board's memory (NVS) apply, and changing `secrets.h` has no effect until `config reset`.

## 6.6 Serial monitor commands

Table: All firmware commands

| Command | Action | Changes data |
|---|---|---|
| `help` or `?` | list of commands | no |
| `status` | sensors, network, queue, delivery | no |
| `sensors` | measure now without saving | no |
| `queue` | queue status and the oldest record | no |
| `sync` | do not wait for the pause, send now | sends the queue |
| `config show` | settings with hidden passwords | no |
| `config set <key> <value>` | change in RAM | until reboot |
| `config validate` | check the settings | no |
| `config save` | write and apply | settings |
| `config discard` | discard unsaved changes | no |
| `config reset` | restore the `secrets.h` values and reboot | settings; the queue is kept |
| `diag switch on`, `diag switch off` | show the GPIO4 level every 250 ms | no |
| `sim sensor temp`, `light`, `both`, `none` | simulate a sensor **failure** or turn the simulation off | no records are created |
| `ble` | BLE status, `esp32dev_ble` only | no |
| `ble pairing` | text with the **secret key** for the phone, `esp32dev_ble` only | no |
| `reboot` | reboot | no, the queue is kept |

Keys for `config set`: `wifi_ssid`, `wifi_pass`, `api_url`, `ntp_server`, `device_uid`, `device_user`, `device_pass`, `interval_ms` (default 10000), `http_timeout_ms` (5000), `retry_base_ms` (2000), `retry_max_ms` (60000), `max_queue` (500), `ack_enabled`, `switch_enabled`, `switch_online_level` (0).

## 6.7 Normal operation

A sample composed from the message texts in the firmware code. The times, addresses and numbers will differ:

```
=== ESP32 IoT telemetry client 1.0.0-lab4 ===
[CONFIG] loaded from NVS
[STORAGE] Recovered 0 pending message(s) from flash (rejected: 0, quarantined: 0)
[SENSOR] BH1750 at 0x23 (SDA=GPIO17, SCL=GPIO16): OK
[SWITCH] GPIO4 raw=LOW -> network AVAILABLE
[WIFI] Connected: IP=192.168.0.23 RSSI=-55 dBm
[API] Logged in as 'esp32-node-67'
[MEASURE] T=24.40 C L=2.50 lx uid=... -> stored, queue=1, network=online
[SEND] ... (attempt 1) -> POST /telemetry
[SEND] 201 accepted ...
[ACK] ... acknowledged (delivery_status=acknowledged)
[QUEUE] Removed ... from LittleFS, 0 left
```

The order matters: a record is first stored in LittleFS and deleted only after the ACK.

The `sensors` command must end with the word `VALID`. If **either** of the two sensors does not respond, the measurement is marked `INVALID` and is not stored, so there will be no new data on the server.

## 6.8 Connection loss, Store-and-Forward, recovery

1. Wait for `queue=0` in the `[STATUS]` line.
2. Move the switch to offline. Expected: `[SWITCH] GPIO4 stable=HIGH -> network UNAVAILABLE (buffering locally)` and `[WIFI] Radio OFF`.
3. Wait a minute. The `[MEASURE]` lines show `network=offline`, and the `queue` number grows.
4. Type `queue` and note the count and the UID of the oldest record.
5. Type `reboot` or press EN. After startup, `[STORAGE] Recovered N pending message(s)` must show at least as many records.
6. Move the switch back. Expected: `[WIFI] Connected`, `[DELIVERY] Synchronizing N buffered message(s)`, then `[SEND]`, `[ACK]`, `[QUEUE] Removed` for each record, and `[DELIVERY] Queue drained` at the end.
7. In the web client: “Telemetry” shows records with an old measurement time; “Connection events” shows the disconnection and the connection; “Delivery history” shows a longer delay.

After a reboot **without the Internet** the board does not know the exact time until it gets it through NTP. Measurements made before that are marked `unknown (before NTP)` in the queue. If the board is rebooted once more before it gets the time, such records are rejected, because a measurement time must not be invented. So reboot the board only once during the demonstration.

Another way, without the switch: `docker compose stop api`. The board stays on Wi-Fi but shows `[RETRY] ... next try in ... ms`, and the pauses grow up to 60 s. Bring the server back with `docker compose start api`.

## 6.9 Sensor and Wi-Fi problems

> The BH1750 had an unstable connection during earlier trials. Its reliable operation is **[not verified]**. Observe the readings for at least 10 minutes before the demonstration.

1. Type `status` and find the `sensors` line.
2. Disconnect USB, check the wires against the table in 6.2, especially SDA = 17 and SCL = 16, and reconnect.
3. The startup log must contain `FOUND at 0x23`. If it says `Devices found: 0`, the problem is in a wire, a contact or the module. The address `0x5C` means that ADDR is connected to 3.3V.
4. After the contact is fixed, the board retries the BH1750 search by itself every 30 seconds.
5. There is a separate program for a detailed check, `iot-client\diag\i2c_probe`. It temporarily replaces the main firmware and does not touch the queue. Be sure to restore `esp32dev` afterwards (6.3):

```powershell
& $pio run -d iot-client\diag\i2c_probe -t upload --upload-port COM5
```

6. `[WIFI] Connection timeout`: check the name and password, the 2.4 GHz band and the distance to the router.

If a sensor cannot be fixed, say so honestly and show the simulated data of the test stack, calling it simulated. The `sim sensor` command does not create valid values.

# 7 Android and the BLE Data Mule

## 7.1 What verifies what

Table: Verification levels of the Android part

| Level | What it proves | Status |
|---|---|---|
| Kotlin core tests in Docker | protocol, deduplication, synchronization on the ESP32 simulator, sign-in and sign-out | passed, 30 of 30 |
| APK compilation | the code builds | successful |
| Scanner layout tests on a computer | the frame is centred on 10 screen sizes | passed, 2 of 2 |
| Tests on an emulator | operation of Room and Keystore | **not run** |
| Application on a physical phone | interface, permissions, sending to the server | version 1.0.0 was opened on a Xiaomi 13; version 1.1.0 **not verified** |
| Real BLE between the ESP32 and a phone | radio channel | **not verified** |

## 7.2 Android SDK

1. The file `android\local.properties` must contain the SDK path, for example `sdk.dir=C\:\\Users\\<user>\\Android\\Sdk`.
2. Required packages: platform-tools, platform 37, build-tools 36.0.0. They are installed on this computer.
3. On another computer the easiest way is to install Android Studio, open the `android` folder in it and agree to install the packages after reading the licence.

## 7.3 Building and installing

```powershell
.\android\gradlew.bat -p android :app:assembleDebug
```

`BUILD SUCCESSFUL` is expected (1–2 minutes). The resulting file: `android\app\build\outputs\apk\debug\app-debug.apk`. Android 8.0 or newer is required. **[hardware]**

1. On the phone: Settings → About phone → tap the build number seven times, then turn on “USB debugging”.
2. Connect the phone and confirm the request on its screen. Check (the state must be `device`):

```powershell
& "$env:USERPROFILE\Android\Sdk\platform-tools\adb.exe" devices
```

3. Install. The `-r` option keeps the data of the previous version:

```powershell
& "$env:USERPROFILE\Android\Sdk\platform-tools\adb.exe" install -r android\app\build\outputs\apk\debug\app-debug.apk
```

Another way is to copy the APK to the phone and open it, allowing installation from that source.

## 7.4 Setting up the phone

1. In the web client, the administrator creates an account with the **Operator** role on the “Users” page. At present the main database has no such active account.
2. The phone must be in the same network as the computer. Open `http://<computer IP>:8000/health` in the phone's browser. The answer must be `{"status":"ok","database":"connected"}`.
3. Open the “IoT Data Mule” application. On the first start it shows the sign-in form. Enter the address `http://<computer IP>:8000/api/v1` (or only `<computer IP>:8000`), the operator's username and password, and tap “Sign in”. The server checks the account, so it must be running. The next starts open the main screen at once.
   * Another address or password: the account icon at the top right → “Server settings” → “Check and save”. If only the address changed, leave the password empty.
   * Another account: the account icon → “Sign out / change account”. Devices and collected messages stay on the phone.
4. Turn on Bluetooth and grant the application “Nearby devices” (Android 12 and newer) or location (Android 8–11). The camera is needed only for the QR code.

## 7.5 BLE scenario **[not verified]**

1. Upload `esp32dev_ble` (6.3).
2. Type `ble pairing` in the serial monitor. The line `iotmule:1:<UID>:<key>` is secret, do not show it in the video.
3. In the application: “Scan QR code”, allow the camera and place the code inside the frame. The frame turns green and the device appears in the list. Without a QR code: “Enter code manually” → enter the line → “Add”.
4. Move the ESP32 switch to offline. BLE works **only without a network**: the monitor must show `[BLE] Advertising started`. The `ble` command shows the status.
5. Accumulate a few measurements. The time on the board must have been set before the disconnection, because records without a time are not transferred over BLE.
6. Come close with the phone and tap “Read over BLE”. Expected: “New: …, already stored: …”, and the “Waiting to be sent to the server” counter grows.
7. Return to the server's network and tap “Send to server”. Expected: “Confirmed by the server: N”. A synchronization session appears in the web client, and the telemetry shows the Android source.
8. Come close to the ESP32 again (it is still offline) and repeat the reading. Only now does the board learn about the acknowledgement and delete the records from the queue.

The phone database is the file `mule.db`, tables `messages` and `devices`. To view it: Android Studio → View → Tool Windows → App Inspection **[not verified]**.

## 7.6 If it does not work

Table: Application messages

| Message | What to do |
|---|---|
| Bluetooth is off… | turn on Bluetooth |
| Device “…” was not found nearby… | check the `esp32dev_ble` firmware, the offline state, the distance and the line `[BLE] Advertising started` |
| The device rejected the key… | add the device again with the current `ble pairing` |
| Enter an address like http://… | enter `<computer IP>:8000` or the full address with `/api/v1` |
| Incorrect username or password | check the account; if the password was changed on the server, tap “Sign in” on the main screen and enter the new one |
| The server is not responding… / Could not connect to the server… | check that the system is running, the address, and that the phone is in the same network |
| This is not a Data Mule device code… | scan the code made from the `ble pairing` line |

# 8 Checks and tests

All commands are run from the project root. Logs of previous runs are in the [evidence](evidence/) folder.

## 8.1 Backend

* **Verifies:** API, roles, deduplication, ACK, sessions, migrations, the contract with the ESP32, handling of LLM responses.
* **Requires:** Python only. A separate temporary SQLite database is used.

```powershell
.venv\Scripts\python.exe -m pytest -q
```

**Expected:** `48 passed, 4 skipped`. The skipped tests need PostgreSQL (8.2). Log: `evidence/pytest_sqlite.txt`.

## 8.2 Integration with PostgreSQL

* **Verifies:** simultaneous requests. Tests `test_parallel_ingestion_updates_counters_atomically`, `test_parallel_duplicate_uid_creates_only_one_message`, `test_ingestion_racing_with_session_completion`, `test_parallel_duplicates_and_acknowledgements_do_not_conflict`.
* **Requires:** the running test stack (3.7). Do not use the address of the main database.

Create a separate database inside the stack (once):

```powershell
docker compose -p iotlab5e2e --env-file test.env exec db createdb -U iot_user iot_concurrency_test
```

Prepare the address. The password is read from `test.env` and is not printed:

```powershell
$testDb = 'postgresql+psycopg://iot_user:' + (Select-String '^POSTGRES_PASSWORD=(.*)$' test.env).Matches[0].Groups[1].Value + '@127.0.0.1:15432/iot_concurrency_test'
```

Run the migrations in this database:

```powershell
$env:DATABASE_URL = $testDb; .venv\Scripts\python.exe -m alembic upgrade head; Remove-Item Env:DATABASE_URL
```

Run exactly this file:

```powershell
$env:TEST_DATABASE_URL = $testDb; .venv\Scripts\python.exe -m pytest tests/test_concurrency.py -q; Remove-Item Env:TEST_DATABASE_URL
```

**Expected:** `4 passed`. Log: `evidence/pytest_postgresql.txt`.

> Do not run other test files with `TEST_DATABASE_URL`, and do not leave `DATABASE_URL` set in the PowerShell window: the variable takes priority over `.env`.

## 8.3 Firmware logic on a computer

* **Verifies:** `test_store_and_forward` (15), `test_delivery_logic` (12), `test_ble_mule` (12), `test_config_sensors` (17, including password masking).
* **Requires:** Docker and the Internet. No ESP32 is needed. The project folder is mounted read-only.

```powershell
docker run --rm -v "${PWD}/iot-client:/src:ro" python:3.13 sh -c 'mkdir /w; cd /src; cp -r platformio.ini lib test /w; cd /w; pip install -q platformio; pio test -e native'
```

**Expected** in about a minute: `56 test cases: 56 succeeded`. Log: `evidence/firmware_native_tests.txt`. If the `g++` compiler is installed, `& $pio test -d iot-client -e native` is enough.

## 8.4 Firmware build

* **Verifies:** only that the code builds and fits in flash. No ESP32 is needed.

```powershell
& $pio run -d iot-client -e esp32dev -e esp32dev_ble
```

**Expected:** `SUCCESS` twice, flash 80.2 % and 96.9 %. Log: `evidence/firmware_builds.txt`.

## 8.5 Web client

Install the dependencies once:

```powershell
npm --prefix web ci
```

**Unit tests** (no Docker), expected `13 passed`, log `evidence/web_unit_tests.txt`:

```powershell
npm --prefix web test
```

**Build**, expected `built in`, log `evidence/web_build.txt`:

```powershell
npm --prefix web run build
```

**Browser tests.** They need Edge, the test stack, the data from step 7 of subsection 3.7 and the same PowerShell window in which the passwords were created. The tests create users and devices, so run them **only on the test stack**:

```powershell
$env:WEB_URL = 'http://127.0.0.1:13000'
```

```powershell
npm --prefix web run e2e
```

**Expected:** `8 passed`. They cover signing in, all pages, charts, user and device management, viewer restrictions, filters and signing out. Log: `evidence/web_browser_tests.txt`.

## 8.6 Android

**Core** (Docker; the real firmware protocol code, simulated radio):

```powershell
docker build -f android/test.Dockerfile -t iot-mule-core-test .
```

```powershell
docker run --rm iot-mule-core-test
```

**Expected:** `BUILD SUCCESSFUL`. The test with the real server is skipped unless the `E2E_...` variables are set; the full run, 30 of 30, is saved in `evidence/android_core_tests.txt`.

**Scanner layout** (Android SDK, no phone), expected `BUILD SUCCESSFUL`:

```powershell
.\android\gradlew.bat -p android :app:testDebugUnitTest
```

**APK build** is the command from 7.3, log `evidence/android_app_build.txt`.

**Tests on a device [hardware]**: `RoomMessageStoreTest` (database, Keystore) and `AccountStorageTest` (encrypted account, sign-out, application start). A phone or an emulator is required. They have not been run yet:

```powershell
.\android\gradlew.bat -p android :app:connectedDebugAndroidTest
```

**Warning:** after the tests this command uninstalls the application together with the saved account, devices and collected messages. Send the messages to the server first. On Xiaomi phones, turn on “Install via USB” in the developer options and confirm the installation on the screen within a few seconds.

## 8.7 End-to-end scenarios

* **Verifies**, on the real server and PostgreSQL with a **simulated** IoT client: 1 – normal delivery, 2 – connection loss, 3 – recovery, 4 – retransmissions and duplicates, 5 – administration, 7 – analytics. Scenario 6 (Data Mule) is covered by the tests in 8.6.
* **Requires:** the test stack and the same PowerShell window. The script stops and starts the API of the stack.

```powershell
python scripts/e2e_scenarios.py --api http://127.0.0.1:18000/api/v1 --api-container iotlab5e2e-api-1
```

**Expected:** six `[PASS]` lines and `6 passed, 0 failed (simulated IoT client)`. Saved evidence: `evidence/e2e_scenarios.txt` and `.json`. The option `--out docs/lab5/evidence` would overwrite them with new ones.

## 8.8 Summary checklist

Table: What is verified by what

| Check | Where to run | Expected | Docker | Board or phone |
|---|---|---|---|---|
| Backend | 8.1 | 48 passed, 4 skipped | no | no |
| Integration with PostgreSQL | 8.2 | 4 passed | yes | no |
| Firmware logic | 8.3 | 56 succeeded | yes | no |
| Firmware build | 8.4 | 2 SUCCESS | no | no |
| Web client, unit | 8.5 | 13 passed | no | no |
| Web client, browser | 8.5 | 8 passed | yes | no |
| Android core | 8.6 | BUILD SUCCESSFUL | yes | no |
| Android build | 7.3 | BUILD SUCCESSFUL | no | no |
| End-to-end scenarios | 8.7 | 6 passed | yes | no |
| Store-and-Forward | 8.3, 8.7 (scenarios 2, 3); on the board, 6.8 | records kept, then delivered | yes | for 6.8 |
| Duplicates | 4.4 step 2; 8.2; 8.7 (scenario 4) | one record in the database | yes | no |
| ACK and attempts | 4.4 steps 3, 4 | `acknowledged`, three attempts | yes | no |
| Disconnection and recovery | 8.7 (scenarios 2, 3); on the board, 6.8 | the queue is empty, nothing is missing | yes | for 6.8 |
| Analytics | 8.7 (scenario 7); “Analytics” page | 23.0 °C, 300 lx | yes | no |
| Physical ESP32 | 6.7, 6.8 | `201 accepted`, ACK | yes | **ESP32** |
| Physical phone | 7.3, 7.4 | the application opens, the address is saved | yes | **phone** |
| BLE | 7.5 | the queue has moved to the phone | yes | **both** |

Record the results of hardware checks in the H0–H8 table of [TESTING.md](TESTING.md) together with the date and a photo. Until then they are considered not performed.

# 9 Viewing the database and safety

## 9.1 Read-only connection

Check that the database accepts connections **[read-only]**:

```powershell
docker compose exec db pg_isready -U iot_user -d iot_delivery_db
```

Expected: `accepting connections`. Define a short `sql` command for the current window. It forbids writing: if you try to change something, PostgreSQL answers `cannot execute ... in a read-only transaction`.

```powershell
function sql($q) { docker compose exec -e PGOPTIONS="-c default_transaction_read_only=on" db psql -U iot_user -d iot_delivery_db -P pager=off -c $q }
```

If you changed `POSTGRES_USER` or `POSTGRES_DB` in `.env`, use your own values.

## 9.2 Queries

Devices:

```powershell
sql "SELECT device_uid, status, last_seen_at FROM devices ORDER BY device_uid;"
```

Latest measurements:

```powershell
sql "SELECT m.message_uid, d.device_uid, m.temperature, m.light_level, m.delivery_status, m.received_at FROM telemetry_messages m JOIN devices d ON d.id = m.device_id ORDER BY m.received_at DESC LIMIT 10;"
```

Delivery attempts:

```powershell
sql "SELECT m.message_uid, a.attempt_number, a.result, a.attempted_at FROM delivery_attempts a JOIN telemetry_messages m ON m.id = a.message_id ORDER BY a.attempted_at DESC LIMIT 10;"
```

Users (without password hashes):

```powershell
sql "SELECT username, role, status, last_login_at FROM users ORDER BY username;"
```

Synchronization sessions:

```powershell
sql "SELECT status, messages_received, messages_synchronized, messages_duplicated, started_at FROM synchronization_sessions ORDER BY started_at DESC LIMIT 10;"
```

Proof that there are no duplicates, `(0 rows)`:

```powershell
sql "SELECT message_uid, count(*) FROM telemetry_messages GROUP BY message_uid HAVING count(*) > 1;"
```

Migration version, expected `0004_global_message_uid (head)`:

```powershell
docker compose exec api alembic current
```

## 9.3 Backup

Creates a file and does not change the database. Make a backup before any change to the database settings. Run it in PowerShell 7:

```powershell
.\scripts\db_backup.ps1
```

The file `backups\iot_<date>_<time>.dump` appears. It contains all the data, including password hashes, so do not give it to anyone. Git ignores it.

## 9.4 Restore

The script always restores a backup to a **new** database alongside the current one, which does not change **[changes]**:

```powershell
.\scripts\db_restore.ps1 -BackupFile .\backups\<file>.dump
```

At the end it shows the number of devices, messages and attempts. Compare them with the current database. To make the system work with the restored database, set its name in `POSTGRES_DB` in the `.env` file and run `docker compose up -d --wait`. To go back, restore the previous name.

## 9.5 Dangerous commands

Table: **[DANGEROUS]** Commands that destroy data. They are not needed for work or the demonstration

| Command | Consequence |
|---|---|
| `docker compose down -v` | deletes the database of the main system |
| `docker volume rm`, `docker system prune --volumes` | deletes volumes with databases |
| SQL `DELETE`, `TRUNCATE`, `DROP`, `UPDATE` | deletes or corrupts records |
| `alembic downgrade` | deletes columns and tables with data |
| PlatformIO `-t erase`, `-t uploadfs` | deletes the ESP32 queue |
| uninstalling the application or “Clear data” on the phone | deletes messages that have not been sent yet |

# 10 Troubleshooting

Start with three commands **[read-only]**: they show which part is not working.

```powershell
docker compose ps
```

```powershell
Invoke-RestMethod http://localhost:8000/health
```

```powershell
docker compose logs --tail 50 api
```

Table: Server, database, web client

| Symptom | Cause | What to do |
|---|---|---|
| `failed to connect to the docker API` or `Cannot connect to the Docker daemon` | Docker Desktop is not running | start it, wait for “Engine running” |
| `port is already allocated` | the port is in use | 2.5: find the program or change the port in `.env` |
| `set ... in .env` or an empty `POSTGRES_PASSWORD` | there is no `.env` | `python scripts/init_env.py` |
| `api` is in the `Restarting` state | an error during startup | `docker compose logs --tail 50 api`: the last line with `Error` names the cause; after a code change, `up -d --build --wait` |
| `password authentication failed` | the password in `.env` is not the one the database was created with | restore the previous password; **do not delete the volume** |
| `connection refused` to `db` | the database is still starting or is stopped | `docker compose ps`, `docker compose logs --tail 50 db`, `docker compose up -d --wait` |
| `/ready` returns 503 | the database is unavailable or migrations have not been applied | compare `schema_revision` and `expected_revision`, read the `api` log |
| an `alembic` error in the log | a migration did not finish | make a backup, save the error text; do not run `downgrade` |
| 401 `Authentication required` | the token has not been entered | Authorize, without quotes and without the word Bearer |
| 401 `Authentication token has expired` | 60 minutes have passed or `JWT_SECRET_KEY` was changed | sign in again |
| 403 `Role ... is not permitted` | the role has no permission | table in 4.2 |
| `User account is blocked` | the account is blocked | another administrator clicks “Activate” |
| Swagger is a blank page | no access to cdn.jsdelivr.net | check the Internet; `/health` still works |
| “The API server is temporarily unavailable.” | nginx works, `api` does not | `docker compose ps`, `docker compose up -d --wait` |
| “Cannot reach the server…” | `web` or Docker is stopped | the same |
| empty “Overview” or charts | no data for the selected period | select “Last 30 days”; check 9.2; make sure the port is 3000, not 13000 |

Table: ESP32

| Symptom | Cause | What to do |
|---|---|---|
| `device list` shows no port | charge-only cable or no driver | another cable; Device Manager → Ports; CP210x or CH340 driver |
| `Access is denied` for COM | the port is in use | close the other serial monitor |
| `[WIFI] Connection timeout` | wrong network credentials or 5 GHz | `config show`, 6.5 |
| no connection attempts, `UNAVAILABLE` | the switch is offline | move it, `diag switch on` |
| Wi-Fi works but `[RETRY]` repeats | the computer's IP has changed, the server is stopped or the firewall blocks it | open `http://<IP>:8000/health` from a phone in the same network; correct `api_url` |
| `[API] Login failed` | wrong `device_user` or `device_pass`, or the account is blocked | 6.4, 6.5 |
| `Check device registration / DEVICE account` | the UID is not registered or belongs to another account | compare `device_uid` with the “Devices” page |
| `[DELIVERY] Waiting for NTP time` | no Internet to determine the time | give the network Internet access or change `ntp_server` |
| `[SENSOR] INVALID reading` | one of the sensors did not respond | `sensors`: the state of each is in brackets; 6.9 |
| `sensor_unavailable` for the light level, `Devices found: 0` | I2C break, BH1750 | 6.9, steps 2–5 |
| the queue does not shrink | no network, sign-in or time | `status`, then `sync` and read the `[SEND]` or `[RETRY]` line; do not erase the queue |
| the server shows “Received, no ACK” | the acknowledgement was lost | wait for a retry or type `sync`; check that `ack_enabled` is on |

Table: Android and synchronization

| Symptom | Cause | What to do |
|---|---|---|
| `SDK location not found` | no `android\local.properties` | 7.2 |
| `Failed to find target` or `license` | an SDK package is missing | install it through Android Studio after reading the licence |
| a Gradle error about the Java version | incompatible JDK | `java -version`; verified with Java 27 |
| `adb` shows `unauthorized` | debugging has not been confirmed | confirm on the phone screen |
| the application asks for a permission or does not scan | the permission was denied | Settings → Apps → IoT Data Mule → Permissions |
| the ESP32 is not visible | regular firmware or the ESP32 has a network | `esp32dev_ble`, offline, the `ble` command |
| sending to the server fails | address, network or role | 7.4, steps 1–3; the role must be operator |
| a session was left unfinished | the connection was lost | tap “Send to server” again: no duplicates will be created |

# 11 Full demonstration scenario for Laboratory Work No. 5

The duration is 12–14 minutes. A shorter script for the video is in [DEMO_SCRIPT.md](DEMO_SCRIPT.md).

## 11.1 Preparing for the demonstration

1. Start the main system (quick start, steps 1–5).
2. Start the test stack with simulated data (3.7). For steps 3–5, authorize in its Swagger and create `DEMO-01` (4.3).
3. Connect the ESP32 and check `status`: `net=ONLINE`, `queue=0`, sensors OK.
4. Open the tabs: web client 3000, Swagger 18000, web client 13000, the diagram `docs/lab5/diagrams/en/01_architecture.png`.
5. Close `.env`, `test.env` and `secrets.h`. Do not enter passwords while the screen is being shown.

## 11.2 Steps

Table: Main part

| Time | Open and do | What is visible | What to say | Requirement |
|---|---|---|---|---|
| 0:00 | architecture diagram | five components | “The system delivers sensor data over an unreliable channel. If there is no connection, the ESP32 stores the measurements in its memory.” | architecture |
| 0:45 | terminal: `docker compose ps`, then `Invoke-RestMethod http://localhost:3000/ready` | three `healthy`, `ready : True` | “The system is deployed in Docker Compose. Migrations run at startup.” | deployment |
| 1:45 | test stack Swagger: 4.4, steps 1 and 2 | 201, then 200 `duplicate` | “A repeated message does not create a second record.” | API, deduplication |
| 2:45 | Swagger: 4.4, steps 3 and 4 | `acknowledged`, list of attempts | “After the ACK the device may delete the record. All attempts are stored.” | ACK, history |
| 3:30 | Swagger: `GET /admin/users` with the viewer token | 403 | “Permissions are checked by the server, not only by the interface.” | RBAC |
| 4:15 | serial monitor: `sensors` | T, L, `VALID` | “The DHT22 measures temperature and the BH1750 measures the light level.” | sensors |
| 4:45 | serial monitor: wait for a measurement | `[MEASURE]`, `[SEND] 201`, `[ACK]`, `[QUEUE] Removed` | “A record first goes to the local queue and is deleted only after the acknowledgement.” | full data path |
| 5:30 | terminal: the “Latest measurements” query from 9.2 | the same `message_uid` | “The same message is already in PostgreSQL.” | storage |
| 6:00 | web client 3000: “Telemetry”, “Overview” | the same record | “The web client reads data from the database through the API.” | web client |

Table: Operation without a network

| Time | Open and do | What is visible | What to say | Requirement |
|---|---|---|---|---|
| 6:45 | switch to offline, `queue` | `UNAVAILABLE`, the queue grows | “There is no network, but measurements continue and are not lost.” | Store-and-Forward |
| 7:45 | `reboot`, then `queue` | `Recovered N pending`, no fewer records | “The queue is in LittleFS and survives a reboot.” | data retention |
| 8:30 | switch to online | `Synchronizing`, `ACK`, `Queue drained` | “After recovery the device sends the backlog starting with the oldest record.” | recovery |
| 9:15 | web client 3000: “Connection events”, “Delivery history” → “View” | disconnection, connection, longer delay | “You can see when the data was measured and when it was delivered.” | monitoring |

Table: Final part

| Time | Open and do | What is visible | What to say | Requirement |
|---|---|---|---|---|
| 10:00 | web client 13000: “Analytics” | charts | “This is simulated test stack data covering several hours.” | analytics |
| 10:45 | web client 13000: “Users” → “Add user” → “Block”; “Audit log” | new row, audit entries | “Every administrative action is recorded.” | administration |
| 11:45 | `evidence/android_core_tests.txt` and `evidence/firmware_native_tests.txt` | 30 of 30 and 56 of 56 | “The Data Mule was tested on a simulator with the firmware protocol code. Real BLE between the board and a phone has not been verified yet.” | Data Mule |
| 12:30 | `evidence/e2e_scenarios.txt` | scenarios with `PASS` | “The end-to-end scenarios were run on the real server with a simulated client.” | testing |
| 13:00 | `docker compose stop` | containers stopped | “The data stays in the volume.” | operation |

## 11.3 If something goes wrong

* **No board or Wi-Fi:** run the end-to-end scenarios (8.7) instead of steps 4:15–9:15. Say that the client is simulated.
* **The BH1750 does not respond:** show `sensors` with the `INVALID` state and explain that the system does not store incomplete measurements. Then continue with the scenarios in 8.7.
* **BLE:** do not present it as a working feature until 7.5 has been completed on real devices.

## 11.4 Screenshots and photos for the final report

1. [ ] Photo of the assembled circuit: ESP32, DHT22, BH1750, switch.
2. [ ] Serial monitor: `status` and `sensors` with the `VALID` state.
3. [ ] Serial monitor: `[SEND] 201`, `[ACK]`, `[QUEUE] Removed`.
4. [ ] Serial monitor: the queue while offline and `Queue drained` after recovery.
5. [ ] Web client 3000: ESP32 messages in “Telemetry” and the disconnection in “Connection events”.
6. [ ] `docker compose ps` with three `healthy`.
7. [ ] Swagger: responses 201, 200 `duplicate`, 403.
8. [ ] The application on a phone, if it has been verified.
9. [ ] BLE: the phone screen and the serial monitor, if 7.5 has been completed.

The images in `docs/lab5/screenshots` were taken on the test stack with simulated data. You need to take the hardware photos yourself.

# 12 What has not been verified yet

Table: Status of the unverified parts

| Part | What is known | What is needed |
|---|---|---|
| Lab 5 firmware on the board | uploaded; 24 of 24 messages acknowledged, passwords masked | complete 6.8: connection loss and reboot with a non-empty queue |
| BH1750 stability | the connection was intermittent before | 10 minutes of observation |
| Android application on a phone | the APK is built and signed with a debug key | 7.3, 7.4 |
| Room and Keystore tests | only compiled | a phone or emulator, 8.6 |
| BLE between the ESP32 and a phone | the protocol was tested on a simulator | 7.5 |
| Access to the updated system from another device | checked from this same computer | open `/health` from a phone |
| Explanations by a real language model | the handling was tested with a substitute | configure `LLM_...` |

More details: [DEPLOYMENT.md](DEPLOYMENT.md), [CONFIGURATION.md](CONFIGURATION.md), [TESTING.md](TESTING.md), [BLE_PROTOCOL.md](BLE_PROTOCOL.md).
