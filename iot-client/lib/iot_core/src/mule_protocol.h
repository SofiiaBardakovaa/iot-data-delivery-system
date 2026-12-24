// BLE Data Mule protocol v1, device side (see docs/lab5/BLE_PROTOCOL.md).
//
// Transport-independent: the firmware connects it to a GATT service, the host
// tests and the simulator connect it to memory buffers. It is NOT thread-safe;
// the firmware calls it only from loop(), the same task that owns MessageQueue.
//
// Custody rule: a record leaves the LittleFS queue only after CONFIRM, i.e. when
// the phone reports that the backend has stored it. RECEIVED (the phone has a
// copy) never deletes anything, so a lost phone cannot cause data loss.
#pragma once

#include <cstdint>
#include <deque>
#include <functional>
#include <string>
#include <vector>

#include "message_queue.h"

namespace iot {
namespace mule {

constexpr int kProtocolVersion = 1;
constexpr const char* kServiceUuid = "5f6d0001-9a3b-4c57-8e21-7c4a1b90d2e6";
constexpr const char* kInfoUuid = "5f6d0002-9a3b-4c57-8e21-7c4a1b90d2e6";     // read
constexpr const char* kControlUuid = "5f6d0003-9a3b-4c57-8e21-7c4a1b90d2e6";  // write with response
constexpr const char* kDataUuid = "5f6d0004-9a3b-4c57-8e21-7c4a1b90d2e6";     // notify

constexpr size_t kKeyBytes = 16;
constexpr size_t kNonceBytes = 16;
constexpr size_t kProofBytes = 16;
constexpr size_t kUidDigestBytes = 8;
constexpr size_t kMinFrame = 20;       // ATT_MTU 23 minus 3 bytes of ATT header
constexpr size_t kChunkHeader = 7;     // type, key(4), index, count
constexpr uint16_t kMaxListLimit = 50;

enum Command : uint8_t {
    kAuth = 0x01,      // proof[16]
    kList = 0x02,      // after_key u32, limit u16
    kResend = 0x03,    // key u32
    kReceived = 0x04,  // key u32, uid_digest[8]
    kConfirm = 0x05,   // key u32, uid_digest[8]
};

enum Frame : uint8_t {
    kChunk = 0x81,    // key u32, index u8, count u8, part of (json + crc32)
    kListEnd = 0x82,  // sent u16, remaining u16, last_key u32, untimed u16
    kResult = 0x83,   // command u8, status u8, key u32
};

enum Status : uint8_t {
    kOk = 0,
    kAuthRequired = 1,
    kBadCommand = 2,
    kNotFound = 3,
    kMismatch = 4,  // the key now belongs to another message
    kBusy = 5,
    kIoError = 6,
};

struct Stats {
    uint32_t sentRecords = 0;
    uint32_t receivedAcks = 0;
    uint32_t confirmed = 0;
    uint32_t authFailures = 0;
};

// Returns false when the transport has no free buffer; the same frame is offered again later.
using FrameSink = std::function<bool(const std::string&)>;

std::string proofFor(const std::string& key, const std::string& nonce, const std::string& deviceUid);
std::string uidDigest(const std::string& messageUid);
// Text of the QR label: iotmule:1:<device_uid>:<32 hex digits of the key>
std::string pairingText(const std::string& deviceUid, const std::string& key);

class Peripheral {
public:
    explicit Peripheral(MessageQueue& queue) : queue_(queue) {}

    void configure(const std::string& deviceUid, const std::string& key) {
        deviceUid_ = deviceUid;
        key_ = key;
    }

    // `nonce` must be random for every connection.
    void onConnect(const std::string& nonce);
    void onDisconnect();
    // Usable notification payload = negotiated ATT_MTU - 3.
    void setMaxFrame(size_t bytes) { maxFrame_ = bytes < kMinFrame ? kMinFrame : bytes; }

    // Value of the INFO characteristic (public: identifies the device before authentication).
    std::string info() const;
    void onCommand(const std::string& data);
    // Sends at most one frame. Returns true while more output is waiting.
    bool pump(const FrameSink& send);

    bool connected() const { return connected_; }
    bool authenticated() const { return authenticated_; }
    const Stats& stats() const { return stats_; }

private:
    void pushResult(uint8_t command, uint8_t status, uint32_t key = 0);
    void handleReceipt(uint8_t command, uint32_t key, const std::string& digest);
    bool prepareNextRecord();

    MessageQueue& queue_;
    std::string deviceUid_;
    std::string key_;
    std::string nonce_;
    size_t maxFrame_ = kMinFrame;
    bool connected_ = false;
    bool authenticated_ = false;
    Stats stats_;

    std::deque<std::string> results_;
    // Listing state: records are read from flash one at a time.
    bool sending_ = false;
    bool listing_ = false;
    std::vector<uint32_t> toSend_;
    size_t position_ = 0;
    std::string body_;
    uint32_t bodyKey_ = 0;
    size_t chunk_ = 0;
    uint16_t sent_ = 0;
    uint16_t untimed_ = 0;
    uint16_t remaining_ = 0;
    uint32_t lastKey_ = 0;
};

}  // namespace mule
}  // namespace iot
