#include "switch_logic.h"

namespace iot {

bool SwitchDebouncer::update(int rawLevel, uint32_t nowMs) {
    const int level = rawLevel == kLevelLow ? kLevelLow : kLevelHigh;

    if (!hasStable_) {
        // The very first sample defines the initial state immediately, so
        // the device knows the switch position right after boot.
        hasStable_ = true;
        stable_ = level;
        candidate_ = level;
        candidateSinceMs_ = nowMs;
        return true;
    }

    if (level != candidate_) {
        candidate_ = level;
        candidateSinceMs_ = nowMs;
        return false;
    }

    // Unsigned subtraction is safe across millis() overflow.
    if (candidate_ != stable_ && static_cast<uint32_t>(nowMs - candidateSinceMs_) >= debounceMs_) {
        stable_ = candidate_;
        return true;
    }
    return false;
}

}  // namespace iot
