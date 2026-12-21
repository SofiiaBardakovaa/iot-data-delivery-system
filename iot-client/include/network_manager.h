// Network-availability switch (GPIO4), Wi-Fi connection and NTP time.
#pragma once

#include <Arduino.h>

#include "device_config.h"
#include "switch_logic.h"

enum class NetState : uint8_t {
    BlockedBySwitch,  // switch says "network unavailable": Wi-Fi radio is OFF
    Connecting,
    WaitingRetry,
    Connected,
};

const char* netStateName(NetState state);

// A connectivity change that the delivery manager reports to the backend
// (POST /devices/{id}/events) once a connection is available again.
struct ConnectivityChange {
    bool connected = false;      // true = connected, false = disconnected
    int64_t occurredAtEpoch = 0; // 0 if the clock was not synchronized
    uint32_t uptimeSec = 0;
};

class NetworkManager {
public:
    NetworkManager() : debouncer_(50) {}

    void begin(const iot::DeviceConfig* config);
    void loop();

    // Disconnects and reconnects with the current configuration (after `config save`).
    void applyConfig();

    bool switchAllowsNetwork() const { return allowedBySwitch_; }
    bool isOnline() const { return state_ == NetState::Connected; }
    NetState state() const { return state_; }
    bool timeSynced() const;

    int rawSwitchLevel() const;
    int stableSwitchLevel() const { return debouncer_.stableLevel(); }
    void setSwitchDiagnostics(bool enabled) { diagnostics_ = enabled; }
    bool switchDiagnostics() const { return diagnostics_; }

    // Pops the oldest unreported connectivity change (max 8 kept in RAM).
    bool popChange(ConnectivityChange& out);

    void printStatus(Print& out) const;

private:
    void updateSwitch();
    void startConnect();
    void goOffline(const char* reason);
    void recordChange(bool connected);

    const iot::DeviceConfig* config_ = nullptr;
    iot::SwitchDebouncer debouncer_;
    NetState state_ = NetState::BlockedBySwitch;
    bool allowedBySwitch_ = false;
    bool ntpConfigured_ = false;
    bool diagnostics_ = false;
    uint32_t lastSwitchPollMs_ = 0;
    uint32_t lastDiagPrintMs_ = 0;
    uint32_t connectStartedMs_ = 0;
    uint32_t retryAtMs_ = 0;
    uint32_t connectAttempts_ = 0;

    ConnectivityChange changes_[8];
    uint8_t changeHead_ = 0;
    uint8_t changeCount_ = 0;
};
