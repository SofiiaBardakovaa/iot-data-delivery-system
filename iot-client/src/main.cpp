// ESP32 IoT client - Laboratory work No. 4
// "IoT Data Delivery Control System"
//
// Main cycle (see docs/lab4/diagrams/activity.mmd):
//   switch -> Wi-Fi state -> measure -> validate -> store in LittleFS -> deliver queue -> console
// Every step is non-blocking except single HTTP requests (bounded by http_timeout_ms).

#include <Arduino.h>

#include "api_client.h"
#include "config.h"
#include "config_manager.h"
#include "delivery_manager.h"
#include "device_manager.h"
#include "iso_time.h"
#include "network_manager.h"
#include "sensor_manager.h"
#include "serial_console.h"
#include "storage_manager.h"
#include "telemetry_record.h"
#ifdef IOT_ENABLE_BLE_MULE
#include "ble_mule_service.h"
#endif

namespace {

ConfigManager configManager;
DeviceManager deviceManager;
SensorManager sensorManager;
StorageManager storageManager;
NetworkManager networkManager;
ApiClient apiClient;
DeliveryManager deliveryManager(configManager, networkManager, storageManager, apiClient, deviceManager);
MeasurementStats measurementStats;
#ifdef IOT_ENABLE_BLE_MULE
BleMuleService bleMule(configManager, networkManager, storageManager);
#endif
SerialConsole console(configManager, deviceManager, sensorManager, storageManager, networkManager, deliveryManager,
                      apiClient, measurementStats);

uint32_t lastMeasurementMs = 0;
uint32_t lastStatusLogMs = 0;

// One measurement cycle: read -> validate -> build record -> persist.
void measureAndStore() {
    const SensorSample sample = sensorManager.read();
    if (!sample.valid) {
        ++measurementStats.skippedInvalid;
        Serial.printf("[SENSOR] INVALID reading: temperature=%s (%.2f), light=%s (%.2f) -> not stored\n",
                      iot::readingStatusName(sample.temperatureStatus), sample.temperatureC,
                      iot::readingStatusName(sample.lightStatus), sample.lightLux);
        return;
    }

    iot::TelemetryRecord record;
    // The message_uid is created exactly once here and persisted with the record.
    record.messageUid = iot::buildMessageUid(configManager.get().deviceUid, deviceManager.installId(),
                                             deviceManager.bootId(), deviceManager.nextMessageSequence());
    record.temperature = iot::roundTo(sample.temperatureC, 2);
    record.lightLevel = iot::roundTo(sample.lightLux, 2);
    record.priority = "normal";
    record.collectedAtEpoch = networkManager.timeSynced() ? DeviceManager::nowEpoch() : 0;
    record.bootId = deviceManager.bootId();
    record.uptimeSec = DeviceManager::uptimeSec();

    const iot::EnqueueResult result = storageManager.queue().enqueue(record);
    switch (result) {
        case iot::EnqueueResult::Ok:
            ++measurementStats.enqueued;
            Serial.printf("[MEASURE] T=%.2f C L=%.2f lx uid=%s time=%s -> stored, queue=%u, network=%s\n",
                          record.temperature, record.lightLevel, record.messageUid.c_str(),
                          record.collectedAtEpoch ? iot::formatIso8601Utc(record.collectedAtEpoch).c_str()
                                                  : "pending-NTP",
                          static_cast<unsigned>(storageManager.queue().size()),
                          networkManager.isOnline() ? "online" : "offline");
            break;
        case iot::EnqueueResult::QueueFull:
            ++measurementStats.queueFull;
            Serial.printf("[MEASURE] Queue FULL (%u). Older buffered data is preserved; this reading is dropped\n",
                          static_cast<unsigned>(storageManager.queue().capacity()));
            break;
        case iot::EnqueueResult::IoError:
            ++measurementStats.storageErrors;
            Serial.println("[MEASURE] ERROR: LittleFS write failed, reading not stored");
            break;
    }
}

void logPeriodicStatus() {
    Serial.printf("[STATUS] switch=%s net=%s queue=%u sent=%lu dup=%lu retries=%lu heap=%lu\n",
                  networkManager.switchAllowsNetwork() ? "AVAILABLE" : "UNAVAILABLE",
                  netStateName(networkManager.state()), static_cast<unsigned>(storageManager.queue().size()),
                  static_cast<unsigned long>(deliveryManager.stats().accepted),
                  static_cast<unsigned long>(deliveryManager.stats().duplicates),
                  static_cast<unsigned long>(deliveryManager.stats().retriesScheduled),
                  static_cast<unsigned long>(ESP.getFreeHeap()));
}

}  // namespace

void setup() {
    Serial.begin(115200);
    delay(300);
    Serial.printf("\n\n=== ESP32 IoT telemetry client %s ===\n", kFirmwareVersion);

    deviceManager.begin();
    Serial.printf("[DEVICE] boot #%lu, reset reason: %s\n", static_cast<unsigned long>(deviceManager.bootId()),
                  deviceManager.resetReason());

    configManager.begin();
    Serial.printf("[CONFIG] loaded from %s%s\n", configManager.loadedFromNvs() ? "NVS" : "factory defaults",
                  IOT_HAS_SECRETS ? "" : " (secrets.h not found)");
    for (const auto& error : configManager.errors()) {
        Serial.printf("[CONFIG] INVALID: %s\n", error.c_str());
    }

    storageManager.begin(configManager.get().maxQueueSize);
    sensorManager.begin();
    apiClient.begin(&configManager.get(), SECRET_BACKEND_ROOT_CA);
    networkManager.begin(&configManager.get());
#ifdef IOT_ENABLE_BLE_MULE
    bleMule.begin();
    console.setBleMule(&bleMule);
#endif

    console.printHelp();
    // First measurement after the DHT22 warm-up time (2 s).
    lastMeasurementMs = millis() - configManager.get().measurementIntervalMs + 2500;
}

void loop() {
    networkManager.loop();

    const uint32_t now = millis();
    if (now - lastMeasurementMs >= configManager.get().measurementIntervalMs) {
        lastMeasurementMs = now;
        measureAndStore();  // runs regardless of the network state
    }

    // Validation allocates strings, so it is re-evaluated once per second only.
    static bool configValid = false;
    static uint32_t lastValidationMs = 0;
    if (lastValidationMs == 0 || now - lastValidationMs >= 1000) {
        lastValidationMs = now == 0 ? 1 : now;
        configValid = configManager.isValid();
    }
    if (configValid) {
        deliveryManager.loop();
    }
#ifdef IOT_ENABLE_BLE_MULE
    bleMule.loop();
#endif

    console.loop();

    if (now - lastStatusLogMs >= timing::kStatusLogIntervalMs) {
        lastStatusLogMs = now;
        logPeriodicStatus();
    }
    delay(1);
}
