#include "message_queue.h"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstdlib>

namespace iot {

namespace {

constexpr const char* kSuffix = ".json";
constexpr const char* kTmpSuffix = ".tmp";

bool endsWith(const std::string& s, const std::string& suffix) {
    return s.size() >= suffix.size() && s.compare(s.size() - suffix.size(), suffix.size(), suffix) == 0;
}

std::string keyName(uint32_t key) {
    char buf[24];
    std::snprintf(buf, sizeof(buf), "%010lu%s", static_cast<unsigned long>(key), kSuffix);
    return buf;
}

}  // namespace

std::string MessageQueue::pendingPath(uint32_t key) {
    return std::string(kPendingDir) + "/" + keyName(key);
}

bool MessageQueue::parseKey(const std::string& name, uint32_t& key) {
    if (!endsWith(name, kSuffix)) {
        return false;
    }
    const std::string digits = name.substr(0, name.size() - std::string(kSuffix).size());
    if (digits.empty() || digits.size() > 10) {
        return false;
    }
    for (char c : digits) {
        if (!std::isdigit(static_cast<unsigned char>(c))) {
            return false;
        }
    }
    const unsigned long long value = std::strtoull(digits.c_str(), nullptr, 10);
    if (value == 0 || value > 0xFFFFFFFFull) {
        return false;
    }
    key = static_cast<uint32_t>(value);
    return true;
}

size_t MessageQueue::countFiles(const char* dir) {
    std::vector<std::string> names;
    if (!store_.list(dir, names)) {
        return 0;
    }
    uint32_t key = 0;
    size_t count = 0;
    for (const auto& name : names) {
        if (parseKey(name, key)) {
            ++count;
            // Keys are unique across all directories so moving a record
            // never overwrites an older quarantined/rejected file.
            if (key >= nextKey_) {
                nextKey_ = key + 1;
            }
        }
    }
    return count;
}

bool MessageQueue::begin() {
    if (!store_.ensureDir(kPendingDir) || !store_.ensureDir(kQuarantineDir) || !store_.ensureDir(kRejectedDir)) {
        return false;
    }

    pending_.clear();
    nextKey_ = 1;

    std::vector<std::string> names;
    if (!store_.list(kPendingDir, names)) {
        return false;
    }

    // 1) Recover interrupted atomic writes (power loss between write and rename).
    for (const auto& name : names) {
        if (!endsWith(name, kTmpSuffix)) {
            continue;
        }
        const std::string tmpPath = std::string(kPendingDir) + "/" + name;
        const std::string finalPath = tmpPath.substr(0, tmpPath.size() - std::string(kTmpSuffix).size());
        if (store_.exists(finalPath)) {
            store_.remove(tmpPath);  // the previous complete version is still valid
        } else {
            // Promote it; if it is truncated, peekOldest() will quarantine it.
            store_.rename(tmpPath, finalPath);
        }
    }

    // 2) Index pending records.
    store_.list(kPendingDir, names);
    uint32_t key = 0;
    for (const auto& name : names) {
        if (parseKey(name, key)) {
            pending_.push_back(key);
            if (key >= nextKey_) {
                nextKey_ = key + 1;
            }
        }
    }
    std::sort(pending_.begin(), pending_.end());

    quarantinedCount_ = countFiles(kQuarantineDir);
    rejectedCount_ = countFiles(kRejectedDir);
    unresolvedPossible_ = !pending_.empty();
    return true;
}

EnqueueResult MessageQueue::enqueue(const TelemetryRecord& record) {
    if (pending_.size() >= capacity_) {
        // Existing (older) records are never overwritten: the newest
        // measurement is the one that cannot be stored.
        return EnqueueResult::QueueFull;
    }
    const uint32_t key = nextKey_;
    if (!store_.writeAtomic(pendingPath(key), encodeRecord(record))) {
        return EnqueueResult::IoError;
    }
    ++nextKey_;
    pending_.push_back(key);
    if (record.collectedAtEpoch == 0) {
        unresolvedPossible_ = true;
    }
    return EnqueueResult::Ok;
}

bool MessageQueue::peekOldest(TelemetryRecord& out, uint32_t& key) {
    while (!pending_.empty()) {
        const uint32_t candidate = pending_.front();
        std::string content;
        std::string error;
        if (store_.read(pendingPath(candidate), content) && decodeRecord(content, out, error)) {
            key = candidate;
            return true;
        }
        // Corrupted or unreadable: isolate it so it cannot block the queue.
        if (moveTo(candidate, kQuarantineDir)) {
            ++quarantinedCount_;
        }
        pending_.erase(pending_.begin());
    }
    return false;
}

bool MessageQueue::readRecord(uint32_t key, TelemetryRecord& out) {
    std::string content;
    std::string error;
    return std::find(pending_.begin(), pending_.end(), key) != pending_.end() &&
           store_.read(pendingPath(key), content) && decodeRecord(content, out, error);
}

bool MessageQueue::update(uint32_t key, const TelemetryRecord& record) {
    if (std::find(pending_.begin(), pending_.end(), key) == pending_.end()) {
        return false;
    }
    return store_.writeAtomic(pendingPath(key), encodeRecord(record));
}

bool MessageQueue::remove(uint32_t key) {
    auto it = std::find(pending_.begin(), pending_.end(), key);
    if (it == pending_.end()) {
        return false;
    }
    if (!store_.remove(pendingPath(key))) {
        return false;
    }
    pending_.erase(it);
    return true;
}

bool MessageQueue::moveTo(uint32_t key, const char* dir) {
    const std::string target = std::string(dir) + "/" + keyName(key);
    return store_.rename(pendingPath(key), target);
}

bool MessageQueue::reject(uint32_t key) {
    auto it = std::find(pending_.begin(), pending_.end(), key);
    if (it == pending_.end() || !moveTo(key, kRejectedDir)) {
        return false;
    }
    pending_.erase(it);
    ++rejectedCount_;
    return true;
}

TimestampResolution MessageQueue::resolveTimestamps(uint32_t currentBootId, int64_t nowEpoch, uint32_t nowUptimeSec) {
    TimestampResolution result;
    std::vector<uint32_t> snapshot = pending_;
    for (uint32_t key : snapshot) {
        std::string content;
        std::string error;
        TelemetryRecord record;
        if (!store_.read(pendingPath(key), content) || !decodeRecord(content, record, error)) {
            continue;  // handled (quarantined) by peekOldest()
        }
        if (record.collectedAtEpoch != 0) {
            continue;
        }
        if (record.bootId == currentBootId && record.uptimeSec <= nowUptimeSec) {
            // Same boot: monotonic uptime gives the exact age of the measurement.
            record.collectedAtEpoch = nowEpoch - static_cast<int64_t>(nowUptimeSec - record.uptimeSec);
            if (update(key, record)) {
                ++result.resolved;
            }
        } else if (reject(key)) {
            // Measured during an earlier boot that never had a valid clock:
            // the real collection time is unknown and must not be invented.
            ++result.unresolvable;
        }
    }
    unresolvedPossible_ = false;
    return result;
}

}  // namespace iot
