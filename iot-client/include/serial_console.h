// Serial (USB, 115200 baud) command console: configuration, diagnostics, device management.
#pragma once

#include <Arduino.h>

#include "config_manager.h"
#include "delivery_manager.h"
#include "device_manager.h"
#include "network_manager.h"
#include "sensor_manager.h"
#include "storage_manager.h"

class BleMuleService;

class SerialConsole {
public:
    SerialConsole(ConfigManager& config, DeviceManager& device, SensorManager& sensors, StorageManager& storage,
                  NetworkManager& network, DeliveryManager& delivery, ApiClient& api, MeasurementStats& measurement)
        : config_(config), device_(device), sensors_(sensors), storage_(storage), network_(network),
          delivery_(delivery), api_(api), measurement_(measurement) {}

    void loop();
    // Only the esp32dev_ble build provides a service; otherwise the `ble` command is unavailable.
    void setBleMule(BleMuleService* service) { ble_ = service; }
    void printStatus();
    void printHelp();

private:
    void execute(String line);
    void handleConfig(const String& args);
    void printQueue();
    void printSensorsNow();

    ConfigManager& config_;
    DeviceManager& device_;
    SensorManager& sensors_;
    StorageManager& storage_;
    NetworkManager& network_;
    DeliveryManager& delivery_;
    ApiClient& api_;
    MeasurementStats& measurement_;
    BleMuleService* ble_ = nullptr;
    String buffer_;
};
