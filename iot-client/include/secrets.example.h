// Example secrets file. Copy to include/secrets.h (git-ignored) and fill in.
// These values are used ONLY as factory defaults on the first boot (or after
// `config reset`); afterwards the configuration lives in NVS and can be
// changed via the serial console (`config set <key> <value>` + `config save`).
#pragma once

#define SECRET_WIFI_SSID "your-wifi-ssid"
#define SECRET_WIFI_PASSWORD "your-wifi-password"

// Base URL of the FastAPI backend INCLUDING the API prefix.
// Use the LAN IP of the computer running uvicorn (not localhost!), e.g.:
//   uvicorn app.main:app --host 0.0.0.0 --port 8000
#define SECRET_API_BASE_URL "http://192.168.0.10:8000/api/v1"

// device_uid of a device registered via POST /api/v1/devices.
#define SECRET_DEVICE_UID "ESP32-NODE-67"

// DEVICE-role account created via POST /api/v1/admin/users with
// "role": "device" and "device_id": <UUID of the device above>.
// See iot-client/tools/provision_device.py.
#define SECRET_DEVICE_USERNAME "esp32-node-67"
#define SECRET_DEVICE_PASSWORD "change-me-device-password"

// Optional: PEM root CA certificate when SECRET_API_BASE_URL uses https://
// #define SECRET_BACKEND_ROOT_CA "-----BEGIN CERTIFICATE-----\n...\n-----END CERTIFICATE-----\n"
