#include "backoff.h"

namespace iot {

uint32_t exponentialCeilingMs(uint32_t attempt, const BackoffPolicy& policy) {
    if (attempt == 0 || policy.baseMs == 0) {
        return 0;
    }
    uint64_t value = policy.baseMs;
    for (uint32_t i = 1; i < attempt; ++i) {
        value *= 2;
        if (value >= policy.maxMs) {
            return policy.maxMs;
        }
    }
    return value > policy.maxMs ? policy.maxMs : static_cast<uint32_t>(value);
}

uint32_t backoffWithJitterMs(uint32_t attempt, const BackoffPolicy& policy, uint32_t random32) {
    const uint32_t ceiling = exponentialCeilingMs(attempt, policy);
    if (ceiling == 0) {
        return 0;
    }
    const uint32_t half = ceiling / 2;
    const uint32_t span = ceiling - half;  // random part in [0, span]
    return half + static_cast<uint32_t>(random32 % (static_cast<uint64_t>(span) + 1));
}

}  // namespace iot
