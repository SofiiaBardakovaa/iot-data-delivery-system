// Persistent configuration in ESP32 NVS (Preferences library).
#pragma once

#include <string>
#include <vector>

#include "device_config.h"

class ConfigManager {
public:
    // Loads settings from NVS; falls back to factory defaults (secrets.h) on first boot.
    void begin();

    const iot::DeviceConfig& get() const { return config_; }
    iot::DeviceConfig& edit() { return config_; }

    bool isValid() const { return iot::validateConfig(config_).empty(); }
    std::vector<std::string> errors() const { return iot::validateConfig(config_); }

    // Validates and writes all keys to NVS. Returns false if invalid or NVS failed.
    bool save(std::vector<std::string>& errors);
    // Discards unsaved edits by re-reading NVS.
    void reload();
    // Restores factory defaults (secrets.h / config.h) and saves them to NVS.
    bool resetToDefaults();

    bool loadedFromNvs() const { return loadedFromNvs_; }

    static iot::DeviceConfig factoryDefaults();

private:
    static std::string nvsKey(const std::string& key);
    void load();

    iot::DeviceConfig config_;
    bool loadedFromNvs_ = false;
};
