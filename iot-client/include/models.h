// Runtime data structures shared between firmware modules.
#pragma once

#include <Arduino.h>

#include "sensor_validation.h"

struct SensorSample {
    bool valid = false;  // both readings passed validation
    float temperatureC = NAN;
    float lightLux = NAN;
    iot::ReadingStatus temperatureStatus = iot::ReadingStatus::SensorUnavailable;
    iot::ReadingStatus lightStatus = iot::ReadingStatus::SensorUnavailable;
};

struct SensorStats {
    uint32_t samples = 0;
    uint32_t validSamples = 0;
    uint32_t temperatureErrors = 0;
    uint32_t lightErrors = 0;
};

struct DeliveryStats {
    uint32_t accepted = 0;       // 201 accepted
    uint32_t duplicates = 0;     // 200 duplicate (already stored earlier)
    uint32_t acknowledged = 0;   // successful POST /ack
    uint32_t removed = 0;        // records deleted from LittleFS after confirmation
    uint32_t transientFailures = 0;
    uint32_t retriesScheduled = 0;
    uint32_t blockedResponses = 0;
    uint32_t rejected = 0;       // moved to /rej after 400/422
    uint32_t logins = 0;
    uint32_t loginFailures = 0;
    int lastHttpCode = 0;
    String lastError;
};

struct MeasurementStats {
    uint32_t enqueued = 0;
    uint32_t queueFull = 0;
    uint32_t storageErrors = 0;
    uint32_t skippedInvalid = 0;
};

// Simulated sensor faults (test scenario 6, serial command `sim sensor ...`).
enum class SensorFault : uint8_t { None, Temperature, Light, Both };
