// Exponential backoff with jitter for retrying telemetry delivery.
#pragma once

#include <cstdint>

namespace iot {

struct BackoffPolicy {
    uint32_t baseMs;  // delay after the first failure
    uint32_t maxMs;   // upper bound of the exponential part
};

// Exponential ceiling for the given failed-attempt number (1-based):
// base * 2^(attempt-1), saturated at maxMs. attempt == 0 returns 0.
uint32_t exponentialCeilingMs(uint32_t attempt, const BackoffPolicy& policy);

// "Equal jitter": half of the ceiling is fixed, the other half is random.
// This keeps a guaranteed minimum pause (no hot retry loops) while still
// de-synchronizing many devices that lost the network at the same moment.
// `random32` is a caller-supplied random value (esp_random() on the ESP32,
// a fixed value in unit tests), which keeps this function deterministic.
uint32_t backoffWithJitterMs(uint32_t attempt, const BackoffPolicy& policy, uint32_t random32);

}  // namespace iot
