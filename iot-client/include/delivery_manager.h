// Store-and-Forward delivery: drains the LittleFS queue to the backend.
#pragma once

#include <Arduino.h>

#include "api_client.h"
#include "config_manager.h"
#include "delivery_policy.h"
#include "device_manager.h"
#include "models.h"
#include "network_manager.h"
#include "storage_manager.h"

class DeliveryManager {
public:
    DeliveryManager(ConfigManager& config, NetworkManager& network, StorageManager& storage, ApiClient& api,
                    DeviceManager& device)
        : config_(config), network_(network), storage_(storage), api_(api), device_(device) {}

    // Called on every loop() iteration; performs at most one HTTP exchange.
    void loop();

    // Cancels the current backoff pause (serial command `sync`).
    void requestImmediateAttempt() { nextAttemptAtMs_ = millis(); }

    const DeliveryStats& stats() const { return stats_; }
    void printStatus(Print& out) const;

private:
    bool ensureLoggedIn();
    void deliverOldest();
    void handleStoredOnServer(uint32_t key, iot::TelemetryRecord& record, const iot::SubmitResponse& response,
                              iot::SubmitOutcome outcome);
    void scheduleRetry(uint32_t key, iot::TelemetryRecord& record, const char* reason);
    void pauseForConfigurationProblem(const HttpResult& result, const char* what);
    void reportConnectivityEvents();
    void reportSyncEvent(const char* type, const char* description, long count);
    bool waitingUntilLater() const { return static_cast<int32_t>(millis() - nextAttemptAtMs_) < 0; }

    ConfigManager& config_;
    NetworkManager& network_;
    StorageManager& storage_;
    ApiClient& api_;
    DeviceManager& device_;

    DeliveryStats stats_;
    uint32_t nextAttemptAtMs_ = 0;
    uint8_t consecutiveAuthFailures_ = 0;
    bool wasOnline_ = false;
    bool waitingForTimeLogged_ = false;
    bool syncInProgress_ = false;
    uint32_t deliveredInSync_ = 0;
};
