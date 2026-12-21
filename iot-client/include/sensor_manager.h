// DHT22 (temperature, GPIO21) and BH1750 (light, I2C SDA=GPIO17 / SCL=GPIO16).
#pragma once

#include <BH1750.h>
#include <DHT.h>

#include "models.h"
#include "sensor_validation.h"

class SensorManager {
public:
    SensorManager();

    // Initializes both sensors. Returns false if any sensor failed to start;
    // the firmware keeps running and retries the failed sensor later.
    bool begin();

    // Reads both sensors and validates the values. Non-blocking apart from the
    // DHT22 single-wire transfer (~5 ms). Must not be called more often than
    // every 2 s (enforced by the minimum measurement interval).
    SensorSample read();

    bool dhtResponding() const { return dhtResponding_; }
    bool bh1750Ready() const { return bhReady_; }
    const SensorStats& stats() const { return stats_; }

    void setSimulatedFault(SensorFault fault) { fault_ = fault; }
    SensorFault simulatedFault() const { return fault_; }

private:
    bool initBh1750();

    DHT dht_;
    BH1750 lightMeter_;
    iot::SensorLimits limits_;
    SensorStats stats_;
    SensorFault fault_ = SensorFault::None;
    bool bhReady_ = false;
    bool dhtResponding_ = false;
    uint32_t lastBhInitAttemptMs_ = 0;
};
