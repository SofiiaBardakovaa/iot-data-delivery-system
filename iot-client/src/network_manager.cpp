#include "network_manager.h"

#include <WiFi.h>
#include <time.h>

#include "config.h"
#include "device_manager.h"
#include "iso_time.h"

namespace {
// lwIP SNTP keeps the pointer to the server name, so it must not live in a
// std::string that can be reallocated by `config set`.
char gNtpServer[65] = "pool.ntp.org";
}  // namespace

const char* netStateName(NetState state) {
    switch (state) {
        case NetState::BlockedBySwitch: return "OFFLINE (blocked by switch)";
        case NetState::Connecting: return "CONNECTING";
        case NetState::WaitingRetry: return "WAITING_RETRY";
        case NetState::Connected: return "ONLINE";
    }
    return "UNKNOWN";
}

void NetworkManager::begin(const iot::DeviceConfig* config) {
    config_ = config;

    // GPIO4 with the internal pull-up: an open contact reads HIGH, a contact
    // closed to GND reads LOW. Only 3.3 V logic is involved; never connect 5 V here.
    pinMode(pins::kNetworkSwitch, INPUT_PULLUP);
    delay(5);

    WiFi.persistent(false);       // do not duplicate credentials in the Wi-Fi NVS area
    WiFi.setAutoReconnect(false); // reconnection is controlled by this class (switch!)
    WiFi.mode(WIFI_OFF);

    debouncer_.update(digitalRead(pins::kNetworkSwitch), millis());
    allowedBySwitch_ = !config_->switchEnabled ||
                       iot::isNetworkAllowed(debouncer_.stableLevel(), config_->switchOnlineLevel);
    Serial.printf("[SWITCH] GPIO%u raw=%s -> network %s%s\n", pins::kNetworkSwitch,
                  debouncer_.stableLevel() == iot::kLevelLow ? "LOW" : "HIGH",
                  allowedBySwitch_ ? "AVAILABLE" : "UNAVAILABLE",
                  config_->switchEnabled ? "" : " (switch disabled in config)");
    state_ = NetState::BlockedBySwitch;
    if (allowedBySwitch_) {
        startConnect();
    }
}

int NetworkManager::rawSwitchLevel() const {
    return digitalRead(pins::kNetworkSwitch);
}

bool NetworkManager::timeSynced() const {
    return iot::isPlausibleEpoch(DeviceManager::nowEpoch());
}

void NetworkManager::updateSwitch() {
    const uint32_t now = millis();
    if (now - lastSwitchPollMs_ < timing::kSwitchPollMs) {
        return;
    }
    lastSwitchPollMs_ = now;

    const int raw = digitalRead(pins::kNetworkSwitch);
    const bool changed = debouncer_.update(raw, now);

    if (diagnostics_ && now - lastDiagPrintMs_ >= 250) {
        lastDiagPrintMs_ = now;
        const bool wouldAllow = iot::isNetworkAllowed(debouncer_.stableLevel(), config_->switchOnlineLevel);
        Serial.printf("[DIAG] GPIO%u raw=%d (%s) stable=%d -> %s\n", pins::kNetworkSwitch, raw,
                      raw == 0 ? "LOW: contact closed to GND" : "HIGH: contact open", debouncer_.stableLevel(),
                      wouldAllow ? "network AVAILABLE" : "network UNAVAILABLE");
    }

    const bool allowed = !config_->switchEnabled ||
                         iot::isNetworkAllowed(debouncer_.stableLevel(), config_->switchOnlineLevel);
    if (changed || allowed != allowedBySwitch_) {
        if (allowed != allowedBySwitch_) {
            Serial.printf("[SWITCH] GPIO%u stable=%s -> network %s\n", pins::kNetworkSwitch,
                          debouncer_.stableLevel() == iot::kLevelLow ? "LOW" : "HIGH",
                          allowed ? "AVAILABLE (reconnecting)" : "UNAVAILABLE (buffering locally)");
        }
        allowedBySwitch_ = allowed;
    }
}

void NetworkManager::startConnect() {
    if (config_->wifiSsid.empty()) {
        Serial.println("[WIFI] SSID is not configured; use `config set wifi_ssid ...`");
        state_ = NetState::WaitingRetry;
        retryAtMs_ = millis() + 30000;
        return;
    }
    ++connectAttempts_;
    Serial.printf("[WIFI] Connecting to '%s' (attempt %lu)...\n", config_->wifiSsid.c_str(),
                  static_cast<unsigned long>(connectAttempts_));
    WiFi.mode(WIFI_STA);
    WiFi.begin(config_->wifiSsid.c_str(), config_->wifiPassword.c_str());
    connectStartedMs_ = millis();
    state_ = NetState::Connecting;
}

void NetworkManager::goOffline(const char* reason) {
    const bool wasConnected = state_ == NetState::Connected;
    WiFi.disconnect(true);
    WiFi.mode(WIFI_OFF);
    state_ = NetState::BlockedBySwitch;
    if (wasConnected) {
        recordChange(false);
    }
    Serial.printf("[WIFI] Radio OFF: %s\n", reason);
}

void NetworkManager::recordChange(bool connected) {
    ConnectivityChange change;
    change.connected = connected;
    change.occurredAtEpoch = timeSynced() ? DeviceManager::nowEpoch() : 0;
    change.uptimeSec = DeviceManager::uptimeSec();
    const uint8_t capacity = sizeof(changes_) / sizeof(changes_[0]);
    const uint8_t index = (changeHead_ + changeCount_) % capacity;
    changes_[index] = change;
    if (changeCount_ < capacity) {
        ++changeCount_;
    } else {
        changeHead_ = (changeHead_ + 1) % capacity;  // drop the oldest event (diagnostics only)
    }
}

bool NetworkManager::popChange(ConnectivityChange& out) {
    if (changeCount_ == 0) {
        return false;
    }
    out = changes_[changeHead_];
    changeHead_ = (changeHead_ + 1) % (sizeof(changes_) / sizeof(changes_[0]));
    --changeCount_;
    return true;
}

void NetworkManager::applyConfig() {
    if (state_ != NetState::BlockedBySwitch) {
        goOffline("configuration changed");
    }
    state_ = NetState::WaitingRetry;
    retryAtMs_ = millis();
}

void NetworkManager::loop() {
    updateSwitch();
    const uint32_t now = millis();

    if (!allowedBySwitch_) {
        if (state_ != NetState::BlockedBySwitch) {
            goOffline("network unavailable (switch)");
        }
        return;
    }

    switch (state_) {
        case NetState::BlockedBySwitch:
            startConnect();
            break;

        case NetState::Connecting:
            if (WiFi.status() == WL_CONNECTED) {
                state_ = NetState::Connected;
                connectAttempts_ = 0;
                Serial.printf("[WIFI] Connected: IP=%s RSSI=%d dBm\n", WiFi.localIP().toString().c_str(),
                              WiFi.RSSI());
                if (!ntpConfigured_ || config_->ntpServer != gNtpServer) {
                    strncpy(gNtpServer, config_->ntpServer.c_str(), sizeof(gNtpServer) - 1);
                    configTime(0, 0, gNtpServer, "time.google.com");  // UTC
                    ntpConfigured_ = true;
                    Serial.printf("[TIME] NTP synchronization requested (%s)\n", gNtpServer);
                }
                recordChange(true);
            } else if (now - connectStartedMs_ >= timing::kWifiConnectTimeoutMs) {
                Serial.printf("[WIFI] Connection timeout (status=%d), retry in %lu ms\n", WiFi.status(),
                              static_cast<unsigned long>(timing::kWifiRetryPauseMs));
                WiFi.disconnect(true);
                state_ = NetState::WaitingRetry;
                retryAtMs_ = now + timing::kWifiRetryPauseMs;
            }
            break;

        case NetState::WaitingRetry:
            if (static_cast<int32_t>(now - retryAtMs_) >= 0) {
                startConnect();
            }
            break;

        case NetState::Connected:
            if (WiFi.status() != WL_CONNECTED) {
                Serial.println("[WIFI] Connection lost (access point unreachable), reconnecting");
                recordChange(false);
                WiFi.disconnect(true);
                state_ = NetState::WaitingRetry;
                retryAtMs_ = now + timing::kWifiRetryPauseMs;
            }
            break;
    }
}

void NetworkManager::printStatus(Print& out) const {
    out.printf("  switch GPIO%u    : raw=%d stable=%s, online level=%s, %s\n", pins::kNetworkSwitch, rawSwitchLevel(),
               debouncer_.stableLevel() == iot::kLevelLow ? "LOW" : "HIGH",
               config_->switchOnlineLevel == 0 ? "LOW" : "HIGH",
               config_->switchEnabled ? "enabled" : "DISABLED (always online)");
    out.printf("  network         : %s\n", netStateName(state_));
    if (state_ == NetState::Connected) {
        out.printf("  wifi            : SSID '%s', IP %s, RSSI %d dBm\n", config_->wifiSsid.c_str(),
                   WiFi.localIP().toString().c_str(), WiFi.RSSI());
    }
    if (timeSynced()) {
        out.printf("  clock (UTC)     : %s\n", iot::formatIso8601Utc(DeviceManager::nowEpoch()).c_str());
    } else {
        out.println("  clock (UTC)     : NOT SYNCHRONIZED (waiting for NTP)");
    }
}
