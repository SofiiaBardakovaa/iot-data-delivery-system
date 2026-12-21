#include "iso_time.h"

#include <cstdio>

namespace iot {

bool isPlausibleEpoch(int64_t epochSeconds) {
    return epochSeconds >= kMinPlausibleEpoch && epochSeconds < kMaxPlausibleEpoch;
}

// Civil date from days since 1970-01-01 (H. Hinnant's algorithm).
// Implemented manually so that the result does not depend on the libc
// timezone settings of the target (ESP32) or the host (unit tests).
static void civilFromDays(int64_t z, int& year, unsigned& month, unsigned& day) {
    z += 719468;
    const int64_t era = (z >= 0 ? z : z - 146096) / 146097;
    const unsigned doe = static_cast<unsigned>(z - era * 146097);
    const unsigned yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    const int64_t y = static_cast<int64_t>(yoe) + era * 400;
    const unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    const unsigned mp = (5 * doy + 2) / 153;
    day = doy - (153 * mp + 2) / 5 + 1;
    month = mp < 10 ? mp + 3 : mp - 9;
    year = static_cast<int>(y + (month <= 2 ? 1 : 0));
}

std::string formatIso8601Utc(int64_t epochSeconds) {
    int64_t days = epochSeconds / 86400;
    int64_t rem = epochSeconds % 86400;
    if (rem < 0) {
        rem += 86400;
        days -= 1;
    }
    int year = 0;
    unsigned month = 0;
    unsigned day = 0;
    civilFromDays(days, year, month, day);

    const unsigned hh = static_cast<unsigned>(rem / 3600);
    const unsigned mm = static_cast<unsigned>((rem % 3600) / 60);
    const unsigned ss = static_cast<unsigned>(rem % 60);

    char buf[32];
    std::snprintf(buf, sizeof(buf), "%04d-%02u-%02uT%02u:%02u:%02uZ", year, month, day, hh, mm, ss);
    return std::string(buf);
}

}  // namespace iot
