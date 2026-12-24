// GATT server of the BLE Data Mule protocol (env:esp32dev_ble only).
#pragma once

#include <Arduino.h>

#include "config_manager.h"
#include "mule_protocol.h"
#include "network_manager.h"
#include "storage_manager.h"

class BleMuleService {
public:
    BleMuleService(ConfigManager& config, NetworkManager& network, StorageManager& storage)
        : config_(config), network_(network), protocol_(storage.queue()) {}

    void begin();
    // Runs in loop(): the only place where the protocol and the queue are touched.
    void loop();
    void printStatus(Print& out) const;
    void printPairing(Print& out) const;

private:
    void updateAdvertising();
    void loadOrCreateKey();

    ConfigManager& config_;
    NetworkManager& network_;
    iot::mule::Peripheral protocol_;
    std::string key_;
    std::string activeUid_;
    bool ready_ = false;
};
