# ESP32 IoT client (Laboratory work No. 4)

Firmware for an ESP32 node of the *IoT data delivery control system*: reads DHT22 temperature and
BH1750 light level, buffers every measurement in LittleFS and delivers it to the existing FastAPI
backend (`../app`) using Store-and-Forward, JWT device authentication, deduplicated retries
(exponential backoff + jitter) and ACK. A toggle switch on GPIO4 simulates network availability.

Documentation (Ukrainian): [`../docs/lab4/`](../docs/lab4/).

## Wiring
| Part | Pin |
|---|---|
| DHT22 DATA | GPIO21 (VCC 3.3V) |
| BH1750 SDA / SCL | GPIO17 / GPIO16 (VCC 3.3V) |
| Switch white / black | GPIO4 (INPUT_PULLUP) / GND |

## Quick start
```powershell
# 1. backend reachable from the LAN (repository root)
.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000
# 2. register device + DEVICE account (asks for admin credentials)
python iot-client/tools/provision_device.py --api http://127.0.0.1:8000/api/v1 --device-uid ESP32-NODE-67 --username esp32-node-67
# 3. secrets
copy iot-client\include\secrets.example.h iot-client\include\secrets.h   # then edit
# 4. build, flash, monitor
cd iot-client
pio run -e esp32dev -t upload
pio device monitor
```
Type `help` in the monitor for console commands (`status`, `config ...`, `queue`, `diag switch on`, ...).

## Tests
```powershell
pio test -e native        # host unit tests for lib/iot_core (needs gcc/g++)
cd ..; .venv\Scripts\python.exe -m pytest tests/test_iot_client_contract.py
```

## Layout
* `lib/iot_core/` – platform-independent logic (queue, codec, policies, validation) – unit tested
* `src/`, `include/` – Arduino modules (sensors, storage, network, API, delivery, config, console)
* `test/` – Unity tests and the JSON contract fixture shared with the backend tests
* `tools/provision_device.py` – provisioning via existing REST endpoints
