// Platform-independent UTC timestamp helpers.
#pragma once

#include <cstdint>
#include <string>

namespace iot {

// Lower bound for a "synchronized" clock: 2024-01-01T00:00:00Z.
// An ESP32 without NTP starts counting from 1970, which must never be sent
// to the backend as `collected_at`.
constexpr int64_t kMinPlausibleEpoch = 1704067200;
// Upper bound: 2100-01-01T00:00:00Z.
constexpr int64_t kMaxPlausibleEpoch = 4102444800;

bool isPlausibleEpoch(int64_t epochSeconds);

// Formats epoch seconds as ISO-8601 UTC, e.g. "2026-12-21T10:15:30Z".
// The trailing "Z" is required by the backend (collected_at must be tz-aware).
std::string formatIso8601Utc(int64_t epochSeconds);

}  // namespace iot
