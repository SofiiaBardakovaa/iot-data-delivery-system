#include "device_config.h"

#include <cctype>
#include <cstdlib>
#include <cstring>

namespace iot {

namespace {

bool startsWith(const std::string& s, const char* prefix) {
    return s.rfind(prefix, 0) == 0;
}

bool parseUint(const std::string& value, uint32_t& out) {
    if (value.empty() || value.size() > 10) {
        return false;
    }
    for (char c : value) {
        if (!std::isdigit(static_cast<unsigned char>(c))) {
            return false;
        }
    }
    const unsigned long long parsed = std::strtoull(value.c_str(), nullptr, 10);
    if (parsed > 0xFFFFFFFFull) {
        return false;
    }
    out = static_cast<uint32_t>(parsed);
    return true;
}

bool parseBool(const std::string& value, bool& out) {
    std::string v;
    for (char c : value) {
        v.push_back(static_cast<char>(std::tolower(static_cast<unsigned char>(c))));
    }
    if (v == "1" || v == "true" || v == "on" || v == "yes") {
        out = true;
        return true;
    }
    if (v == "0" || v == "false" || v == "off" || v == "no") {
        out = false;
        return true;
    }
    return false;
}

std::string mask(const std::string& secret) {
    return secret.empty() ? std::string("<empty>") : std::string(kSecretMask);
}

std::string jsonEscape(const std::string& value) {
    std::string out;
    for (char c : value) {
        if (c == '"' || c == '\\') out.push_back('\\');
        out.push_back(c);
    }
    return out;
}

void replaceAll(std::string& text, const std::string& what) {
    if (what.empty()) return;
    size_t pos = 0;
    while ((pos = text.find(what, pos)) != std::string::npos) {
        text.replace(pos, what.size(), kSecretMask);
        pos += std::strlen(kSecretMask);
    }
}

}  // namespace

bool isValidIdentifier(const std::string& value, size_t minLen, size_t maxLen, const char* extraChars) {
    if (value.size() < minLen || value.size() > maxLen) {
        return false;
    }
    for (char c : value) {
        if (std::isalnum(static_cast<unsigned char>(c))) {
            continue;
        }
        if (std::strchr(extraChars, c) == nullptr) {
            return false;
        }
    }
    return true;
}

std::string normalizeBaseUrl(const std::string& url) {
    std::string result = url;
    while (!result.empty() && result.back() == '/') {
        result.pop_back();
    }
    return result;
}

std::vector<std::string> validateConfig(const DeviceConfig& cfg) {
    std::vector<std::string> errors;

    if (cfg.wifiSsid.empty() || cfg.wifiSsid.size() > 32) {
        errors.push_back("wifi_ssid must contain 1..32 characters");
    }
    if (!cfg.wifiPassword.empty() && (cfg.wifiPassword.size() < 8 || cfg.wifiPassword.size() > 63)) {
        errors.push_back("wifi_pass must be empty (open network) or contain 8..63 characters");
    }

    const bool httpUrl = startsWith(cfg.apiBaseUrl, "http://") || startsWith(cfg.apiBaseUrl, "https://");
    if (!httpUrl || cfg.apiBaseUrl.size() < 12) {
        errors.push_back("api_url must start with http:// or https:// (e.g. http://192.168.0.10:8000/api/v1)");
    }
    if (cfg.apiBaseUrl.find(' ') != std::string::npos) {
        errors.push_back("api_url must not contain spaces");
    }

    // Same pattern as DeviceBase.device_uid in app/schemas/device.py.
    if (!isValidIdentifier(cfg.deviceUid, 2, 64, "._:-")) {
        errors.push_back("device_uid must be 2..64 chars of [A-Za-z0-9._:-]");
    }
    // Same pattern as UserCreate.username in app/schemas/admin.py.
    if (!isValidIdentifier(cfg.deviceUsername, 3, 64, "._-")) {
        errors.push_back("device_user must be 3..64 chars of [A-Za-z0-9._-]");
    }
    if (cfg.devicePassword.empty() || cfg.devicePassword.size() > 128) {
        errors.push_back("device_pass must contain 1..128 characters");
    }
    if (cfg.ntpServer.empty() || cfg.ntpServer.size() > 64) {
        errors.push_back("ntp_server must contain 1..64 characters");
    }

    // DHT22 cannot be sampled faster than once every 2 seconds.
    if (cfg.measurementIntervalMs < 2000 || cfg.measurementIntervalMs > 3600000) {
        errors.push_back("interval_ms must be within 2000..3600000");
    }
    if (cfg.httpTimeoutMs < 1000 || cfg.httpTimeoutMs > 30000) {
        errors.push_back("http_timeout_ms must be within 1000..30000");
    }
    if (cfg.retryBaseMs < 500 || cfg.retryBaseMs > 60000) {
        errors.push_back("retry_base_ms must be within 500..60000");
    }
    if (cfg.retryMaxMs < cfg.retryBaseMs || cfg.retryMaxMs > 3600000) {
        errors.push_back("retry_max_ms must be within retry_base_ms..3600000");
    }
    if (cfg.maxQueueSize < 10 || cfg.maxQueueSize > 2000) {
        errors.push_back("max_queue must be within 10..2000");
    }
    if (cfg.switchOnlineLevel != 0 && cfg.switchOnlineLevel != 1) {
        errors.push_back("switch_online_level must be 0 (LOW) or 1 (HIGH)");
    }
    return errors;
}

const std::vector<std::string>& configKeys() {
    static const std::vector<std::string> keys = {
        "wifi_ssid",     "wifi_pass",       "api_url",        "ntp_server",
        "device_uid",    "device_user",     "device_pass",    "interval_ms",
        "http_timeout_ms", "retry_base_ms", "retry_max_ms",   "max_queue",
        "ack_enabled",   "switch_enabled",  "switch_online_level",
    };
    return keys;
}

bool setConfigField(DeviceConfig& cfg, const std::string& key, const std::string& value, std::string& error) {
    uint32_t number = 0;
    bool flag = false;

    if (key == "wifi_ssid") { cfg.wifiSsid = value; return true; }
    if (key == "wifi_pass") { cfg.wifiPassword = value; return true; }
    if (key == "api_url") { cfg.apiBaseUrl = normalizeBaseUrl(value); return true; }
    if (key == "ntp_server") { cfg.ntpServer = value; return true; }
    if (key == "device_uid") { cfg.deviceUid = value; return true; }
    if (key == "device_user") { cfg.deviceUsername = value; return true; }
    if (key == "device_pass") { cfg.devicePassword = value; return true; }

    uint32_t* numericTarget = nullptr;
    if (key == "interval_ms") numericTarget = &cfg.measurementIntervalMs;
    else if (key == "http_timeout_ms") numericTarget = &cfg.httpTimeoutMs;
    else if (key == "retry_base_ms") numericTarget = &cfg.retryBaseMs;
    else if (key == "retry_max_ms") numericTarget = &cfg.retryMaxMs;
    else if (key == "max_queue") numericTarget = &cfg.maxQueueSize;
    if (numericTarget != nullptr) {
        if (!parseUint(value, number)) {
            error = "value must be a non-negative integer";
            return false;
        }
        *numericTarget = number;
        return true;
    }

    if (key == "ack_enabled" || key == "switch_enabled") {
        if (!parseBool(value, flag)) {
            error = "value must be true/false, on/off or 1/0";
            return false;
        }
        (key == "ack_enabled" ? cfg.ackEnabled : cfg.switchEnabled) = flag;
        return true;
    }

    if (key == "switch_online_level") {
        if (value == "0" || value == "low" || value == "LOW") { cfg.switchOnlineLevel = 0; return true; }
        if (value == "1" || value == "high" || value == "HIGH") { cfg.switchOnlineLevel = 1; return true; }
        error = "value must be 0/low or 1/high";
        return false;
    }

    // The key is not repeated: a missing space (`wifi_passMySecret`) would print the password.
    error = "unknown key (see `config show`)";
    return false;
}

bool isSecretKey(const std::string& key) {
    return key == "wifi_pass" || key == "device_pass";
}

std::string redactSecrets(const std::string& text, const DeviceConfig& cfg) {
    std::string out = text;
    for (const std::string& secret : {cfg.devicePassword, cfg.wifiPassword}) {
        const std::string escaped = jsonEscape(secret);
        replaceAll(out, escaped);
        if (escaped != secret) replaceAll(out, secret);
    }
    return out;
}

std::string getConfigField(const DeviceConfig& cfg, const std::string& key, bool maskSecrets) {
    if (key == "wifi_ssid") return cfg.wifiSsid;
    if (key == "wifi_pass") return maskSecrets ? mask(cfg.wifiPassword) : cfg.wifiPassword;
    if (key == "api_url") return cfg.apiBaseUrl;
    if (key == "ntp_server") return cfg.ntpServer;
    if (key == "device_uid") return cfg.deviceUid;
    if (key == "device_user") return cfg.deviceUsername;
    if (key == "device_pass") return maskSecrets ? mask(cfg.devicePassword) : cfg.devicePassword;
    if (key == "interval_ms") return std::to_string(cfg.measurementIntervalMs);
    if (key == "http_timeout_ms") return std::to_string(cfg.httpTimeoutMs);
    if (key == "retry_base_ms") return std::to_string(cfg.retryBaseMs);
    if (key == "retry_max_ms") return std::to_string(cfg.retryMaxMs);
    if (key == "max_queue") return std::to_string(cfg.maxQueueSize);
    if (key == "ack_enabled") return cfg.ackEnabled ? "true" : "false";
    if (key == "switch_enabled") return cfg.switchEnabled ? "true" : "false";
    // Plain "0"/"1" so the value round-trips through setConfigField() (NVS storage).
    if (key == "switch_online_level") return cfg.switchOnlineLevel == 0 ? "0" : "1";
    return "";
}

}  // namespace iot
