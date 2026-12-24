// Persistent FIFO queue of telemetry records (Store-and-Forward).
//
// Layout on the file system (one small JSON file per message):
//   /q/<seq:10 digits>.json    pending messages, delivered oldest-first
//   /bad/<seq>.json            corrupted / unreadable records (quarantine)
//   /rej/<seq>.json            records the backend permanently rejected (400/422)
//                              or whose collection time can never be determined
//
// A record is deleted from /q ONLY by remove(), which the delivery manager
// calls after the backend confirmed that the message is stored.
// Nothing is ever deleted silently: problematic records are moved, not erased.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "file_store.h"
#include "telemetry_record.h"

namespace iot {

enum class EnqueueResult { Ok, QueueFull, IoError };

struct TimestampResolution {
    size_t resolved = 0;      // timestamps reconstructed from uptime
    size_t unresolvable = 0;  // records from an earlier boot without time -> /rej
};

class MessageQueue {
public:
    static constexpr const char* kPendingDir = "/q";
    static constexpr const char* kQuarantineDir = "/bad";
    static constexpr const char* kRejectedDir = "/rej";

    MessageQueue(IFileStore& store, size_t capacity) : store_(store), capacity_(capacity) {}

    // Scans the file system (recovery after reboot). Must be called first.
    bool begin();

    void setCapacity(size_t capacity) { capacity_ = capacity; }
    size_t capacity() const { return capacity_; }
    size_t size() const { return pending_.size(); }
    bool empty() const { return pending_.empty(); }

    EnqueueResult enqueue(const TelemetryRecord& record);

    // Returns the oldest readable record. Corrupted records met on the way
    // are moved to the quarantine directory and skipped.
    bool peekOldest(TelemetryRecord& out, uint32_t& key);

    // Read-only access for the BLE Data Mule: keys oldest first, and one record by key.
    const std::vector<uint32_t>& pendingKeys() const { return pending_; }
    bool readRecord(uint32_t key, TelemetryRecord& out);

    // Rewrites a pending record (e.g. updated attempt counters).
    bool update(uint32_t key, const TelemetryRecord& record);

    // Deletes a pending record. Call ONLY after confirmed delivery.
    bool remove(uint32_t key);

    // Moves a pending record to /rej (never deleted, kept for diagnostics).
    bool reject(uint32_t key);

    // Fills in collected_at for records measured before NTP synchronization.
    TimestampResolution resolveTimestamps(uint32_t currentBootId, int64_t nowEpoch, uint32_t nowUptimeSec);
    bool needsTimestampResolution() const { return unresolvedPossible_; }

    size_t quarantinedCount() const { return quarantinedCount_; }
    size_t rejectedCount() const { return rejectedCount_; }

    static std::string pendingPath(uint32_t key);

private:
    bool moveTo(uint32_t key, const char* dir);
    size_t countFiles(const char* dir);
    static bool parseKey(const std::string& name, uint32_t& key);

    IFileStore& store_;
    size_t capacity_;
    std::vector<uint32_t> pending_;  // sorted ascending (oldest first)
    uint32_t nextKey_ = 1;
    bool unresolvedPossible_ = true;
    size_t quarantinedCount_ = 0;
    size_t rejectedCount_ = 0;
};

}  // namespace iot
