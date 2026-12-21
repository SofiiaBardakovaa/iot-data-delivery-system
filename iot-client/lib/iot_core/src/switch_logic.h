// Debouncing and interpretation of the "network available" toggle switch.
#pragma once

#include <cstdint>

namespace iot {

constexpr int kLevelLow = 0;
constexpr int kLevelHigh = 1;

// Mechanical contacts bounce for a few milliseconds. A new level is accepted
// only after it has been read continuously for `debounceMs`.
class SwitchDebouncer {
public:
    explicit SwitchDebouncer(uint32_t debounceMs) : debounceMs_(debounceMs) {}

    // Feeds a raw sample. Returns true when the stable (debounced) level changed.
    bool update(int rawLevel, uint32_t nowMs);

    bool hasStableLevel() const { return hasStable_; }
    int stableLevel() const { return stable_; }
    int lastRawLevel() const { return candidate_; }

private:
    uint32_t debounceMs_;
    bool hasStable_ = false;
    int stable_ = kLevelHigh;
    int candidate_ = kLevelHigh;
    uint32_t candidateSinceMs_ = 0;
};

// Maps the debounced GPIO level to the logical network state.
// `onlineLevel` is configurable because the contact layout of the
// three-position switch has not been verified electrically yet.
inline bool isNetworkAllowed(int stableLevel, int onlineLevel) {
    return stableLevel == onlineLevel;
}

}  // namespace iot
