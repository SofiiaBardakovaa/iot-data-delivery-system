// Compile-time hardware configuration and factory defaults.
// Runtime settings are stored in NVS (see config_manager.h) and can be
// changed from the serial console without recompiling.
#pragma once

#include <Arduino.h>

// ---------------------------------------------------------------------------
// Secrets (Wi-Fi, device account). secrets.h is git-ignored; copy
// include/secrets.example.h to include/secrets.h and fill in real values.
// Without secrets.h the firmware still builds, but the configuration is
// invalid until it is entered through the serial console.
// ---------------------------------------------------------------------------
#if __has_include("secrets.h")
#include "secrets.h"
#define IOT_HAS_SECRETS 1
#else
#define IOT_HAS_SECRETS 0
#endif

#ifndef SECRET_WIFI_SSID
#define SECRET_WIFI_SSID ""
#endif
#ifndef SECRET_WIFI_PASSWORD
#define SECRET_WIFI_PASSWORD ""
#endif
#ifndef SECRET_API_BASE_URL
#define SECRET_API_BASE_URL "http://192.168.0.10:8000/api/v1"
#endif
#ifndef SECRET_DEVICE_UID
#define SECRET_DEVICE_UID "ESP32-NODE-01"
#endif
#ifndef SECRET_DEVICE_USERNAME
#define SECRET_DEVICE_USERNAME ""
#endif
#ifndef SECRET_DEVICE_PASSWORD
#define SECRET_DEVICE_PASSWORD ""
#endif
// Optional PEM root certificate for https:// backends (nullptr = not set).
#ifndef SECRET_BACKEND_ROOT_CA
#define SECRET_BACKEND_ROOT_CA nullptr
#endif

namespace pins {
// DHT22: VCC -> 3.3V, DATA/OUT -> GPIO21, GND -> GND.
constexpr uint8_t kDhtData = 21;
// BH1750: VCC -> 3.3V, GND -> GND, SCL -> GPIO16, SDA -> GPIO17 (custom I2C pins).
constexpr uint8_t kI2cSda = 17;
constexpr uint8_t kI2cScl = 16;
// Network-availability switch: white wire -> GPIO4, black wire -> GND.
constexpr uint8_t kNetworkSwitch = 4;
}  // namespace pins

namespace timing {
constexpr uint32_t kSwitchDebounceMs = 50;
constexpr uint32_t kSwitchPollMs = 10;
constexpr uint32_t kWifiConnectTimeoutMs = 15000;   // one connection attempt
constexpr uint32_t kWifiRetryPauseMs = 5000;        // pause between attempts
constexpr uint32_t kNtpWaitMs = 10000;              // wait for first NTP answer
constexpr uint32_t kStatusLogIntervalMs = 30000;    // periodic status line
constexpr uint32_t kInterMessageGapMs = 200;        // pause between queued sends
constexpr uint32_t kDeviceBlockedPauseMs = 60000;   // pause after 403/404/409
constexpr uint32_t kTokenRefreshMarginSec = 60;     // re-login before JWT expiry
}  // namespace timing

// BH1750 I2C address: 0x23 when ADDR pin is LOW/floating, 0x5C when HIGH.
constexpr uint8_t kBh1750Address = 0x23;

constexpr const char* kFirmwareVersion = "1.0.0-lab4";
