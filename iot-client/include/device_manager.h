// Device identity, boot bookkeeping, health diagnostics and reboot.
#pragma once

#include <Arduino.h>

class DeviceManager {
public:
    // Increments the persistent boot counter and loads/creates the install id.
    void begin();

    uint32_t bootId() const { return bootId_; }
    uint32_t installId() const { return installId_; }
    // Per-boot message sequence: (installId, bootId, seq) is unique for every measurement.
    uint32_t nextMessageSequence() { return ++sequence_; }

    static uint32_t uptimeSec();
    static int64_t nowEpoch();  // system clock (meaningful only after NTP sync)

    const char* resetReason() const { return resetReason_; }
    void printHealth(Print& out) const;

    // Restarts the ESP32. Pending messages are already on LittleFS, so nothing is lost.
    [[noreturn]] void reboot(const char* reason);

private:
    uint32_t bootId_ = 0;
    uint32_t installId_ = 0;
    uint32_t sequence_ = 0;
    const char* resetReason_ = "unknown";
};
