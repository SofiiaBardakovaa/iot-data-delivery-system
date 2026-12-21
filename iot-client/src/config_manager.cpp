#include "config_manager.h"

#include <Preferences.h>

#include "config.h"

namespace {
constexpr const char* kNamespace = "iotcfg";
constexpr const char* kVersionKey = "cfg_ver";
constexpr uint32_t kConfigVersion = 1;
}  // namespace

iot::DeviceConfig ConfigManager::factoryDefaults() {
    iot::DeviceConfig cfg;  // numeric defaults are defined in device_config.h
    cfg.wifiSsid = SECRET_WIFI_SSID;
    cfg.wifiPassword = SECRET_WIFI_PASSWORD;
    cfg.apiBaseUrl = iot::normalizeBaseUrl(SECRET_API_BASE_URL);
    cfg.deviceUid = SECRET_DEVICE_UID;
    cfg.deviceUsername = SECRET_DEVICE_USERNAME;
    cfg.devicePassword = SECRET_DEVICE_PASSWORD;
    return cfg;
}

// NVS keys are limited to 15 characters.
std::string ConfigManager::nvsKey(const std::string& key) {
    if (key == "switch_online_level") {
        return "sw_online_lvl";
    }
    return key.size() <= 15 ? key : key.substr(0, 15);
}

void ConfigManager::begin() {
    load();
}

void ConfigManager::reload() {
    load();
}

void ConfigManager::load() {
    config_ = factoryDefaults();
    loadedFromNvs_ = false;

    Preferences prefs;
    if (!prefs.begin(kNamespace, true)) {
        // Namespace does not exist yet (first boot): keep factory defaults.
        return;
    }
    if (prefs.getUInt(kVersionKey, 0) == kConfigVersion) {
        for (const auto& key : iot::configKeys()) {
            const std::string k = nvsKey(key);
            if (!prefs.isKey(k.c_str())) {
                continue;
            }
            const String value = prefs.getString(k.c_str(), "");
            std::string error;
            if (!iot::setConfigField(config_, key, value.c_str(), error)) {
                Serial.printf("[CONFIG] ignoring invalid NVS value for %s: %s\n", key.c_str(), error.c_str());
            }
        }
        loadedFromNvs_ = true;
    }
    prefs.end();
}

bool ConfigManager::save(std::vector<std::string>& errors) {
    errors = iot::validateConfig(config_);
    if (!errors.empty()) {
        return false;
    }
    Preferences prefs;
    if (!prefs.begin(kNamespace, false)) {
        errors.push_back("cannot open NVS namespace");
        return false;
    }
    bool ok = true;
    for (const auto& key : iot::configKeys()) {
        const std::string value = iot::getConfigField(config_, key, false);
        // putString returns the number of bytes written; 0 for an empty string is fine.
        if (prefs.putString(nvsKey(key).c_str(), value.c_str()) != value.size()) {
            ok = false;
            errors.push_back("NVS write failed for " + key);
        }
    }
    ok = ok && prefs.putUInt(kVersionKey, kConfigVersion) > 0;
    prefs.end();
    loadedFromNvs_ = ok;
    return ok;
}

bool ConfigManager::resetToDefaults() {
    Preferences prefs;
    if (prefs.begin(kNamespace, false)) {
        prefs.clear();
        prefs.end();
    }
    config_ = factoryDefaults();
    std::vector<std::string> errors;
    // Defaults may be invalid if secrets.h is absent; they are still active in RAM.
    return save(errors);
}
