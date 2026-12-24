// IoT client configuration model, validation and key/value editing.
// Persistence (NVS / Preferences) lives in the firmware; this file is pure C++
// so validation rules are covered by host-side unit tests.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace iot {

struct DeviceConfig {
    // Network
    std::string wifiSsid;
    std::string wifiPassword;
    // Backend: base URL including the API prefix, e.g. http://192.168.0.10:8000/api/v1
    std::string apiBaseUrl;
    std::string ntpServer = "pool.ntp.org";

    // Identity (must match a device registered via POST /api/v1/devices and
    // a DEVICE user created via POST /api/v1/admin/users bound to it).
    std::string deviceUid;
    std::string deviceUsername;
    std::string devicePassword;

    // Timing
    uint32_t measurementIntervalMs = 10000;
    uint32_t httpTimeoutMs = 5000;
    uint32_t retryBaseMs = 2000;    // matches DEFAULT_RETRY_BASE_DELAY_SECONDS=2.0
    uint32_t retryMaxMs = 60000;    // matches DEFAULT_RETRY_MAX_DELAY_SECONDS=60.0

    // Store-and-Forward
    uint32_t maxQueueSize = 500;
    bool ackEnabled = true;  // call POST /telemetry/{id}/ack after a successful submit

    // Network-availability switch (GPIO4)
    bool switchEnabled = true;
    int switchOnlineLevel = 0;  // 0 = LOW (contact closed to GND) means "network available"
};

// Returns human-readable validation errors; empty vector means valid.
std::vector<std::string> validateConfig(const DeviceConfig& cfg);

// Names of all keys accepted by setConfigField(), in display order.
const std::vector<std::string>& configKeys();

// Updates one field from its textual representation (serial console).
// Returns false and fills `error` if the key is unknown or the value cannot be parsed.
// Range checks are done by validateConfig() so that several related fields
// (retry_base_ms / retry_max_ms) can be edited one after another.
bool setConfigField(DeviceConfig& cfg, const std::string& key, const std::string& value, std::string& error);

// Fixed-length replacement, so that the length of a secret is not revealed either.
constexpr const char* kSecretMask = "********";

// True for keys whose value must never be printed (wifi_pass, device_pass).
bool isSecretKey(const std::string& key);

// Replaces the configured passwords in `text` (also in their JSON-escaped form) with the mask.
// Used for server replies that are printed as error messages.
std::string redactSecrets(const std::string& text, const DeviceConfig& cfg);

// Returns the textual value of a field; secrets are masked when maskSecrets is true.
std::string getConfigField(const DeviceConfig& cfg, const std::string& key, bool maskSecrets);

// Removes trailing slashes from the base URL ("http://h:8000/api/v1/" -> "http://h:8000/api/v1").
std::string normalizeBaseUrl(const std::string& url);

bool isValidIdentifier(const std::string& value, size_t minLen, size_t maxLen, const char* extraChars);

}  // namespace iot
