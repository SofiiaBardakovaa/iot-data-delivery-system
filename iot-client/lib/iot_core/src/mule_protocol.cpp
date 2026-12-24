#include "mule_protocol.h"

#include <ArduinoJson.h>

#include <algorithm>

#include "sha256.h"

namespace iot {
namespace mule {

namespace {

void putU16(std::string& out, uint16_t v) {
    out.push_back(static_cast<char>(v & 0xFF));
    out.push_back(static_cast<char>(v >> 8));
}

void putU32(std::string& out, uint32_t v) {
    for (int shift = 0; shift < 32; shift += 8) {
        out.push_back(static_cast<char>((v >> shift) & 0xFF));
    }
}

uint32_t getU32(const std::string& in, size_t at) {
    uint32_t v = 0;
    for (int i = 3; i >= 0; --i) {
        v = (v << 8) | static_cast<uint8_t>(in[at + i]);
    }
    return v;
}

uint16_t clampU16(size_t v) { return static_cast<uint16_t>(v > 0xFFFF ? 0xFFFF : v); }

}  // namespace

std::string proofFor(const std::string& key, const std::string& nonce, const std::string& deviceUid) {
    return hmacSha256(key, "iot-mule-v1" + nonce + deviceUid).substr(0, kProofBytes);
}

std::string uidDigest(const std::string& messageUid) {
    return sha256(messageUid).substr(0, kUidDigestBytes);
}

std::string pairingText(const std::string& deviceUid, const std::string& key) {
    return "iotmule:1:" + deviceUid + ":" + toHex(key);
}

void Peripheral::onConnect(const std::string& nonce) {
    onDisconnect();
    nonce_ = nonce;
    connected_ = true;
}

void Peripheral::onDisconnect() {
    connected_ = false;
    authenticated_ = false;
    maxFrame_ = kMinFrame;
    nonce_.clear();
    results_.clear();
    sending_ = false;
    toSend_.clear();
    body_.clear();
}

std::string Peripheral::info() const {
    JsonDocument doc;
    doc["proto"] = kProtocolVersion;
    doc["uid"] = deviceUid_;
    doc["pending"] = queue_.size();
    doc["nonce"] = toHex(nonce_);
    std::string out;
    serializeJson(doc, out);
    return out;
}

void Peripheral::pushResult(uint8_t command, uint8_t status, uint32_t key) {
    std::string frame;
    frame.push_back(static_cast<char>(kResult));
    frame.push_back(static_cast<char>(command));
    frame.push_back(static_cast<char>(status));
    putU32(frame, key);
    results_.push_back(frame);
}

void Peripheral::onCommand(const std::string& data) {
    if (!connected_ || data.empty()) {
        return;
    }
    const uint8_t command = static_cast<uint8_t>(data[0]);

    if (command == kAuth) {
        // An empty key means "not provisioned": nobody may authenticate.
        authenticated_ = data.size() == 1 + kProofBytes && key_.size() == kKeyBytes &&
                         constantTimeEquals(data.substr(1), proofFor(key_, nonce_, deviceUid_));
        if (!authenticated_) {
            ++stats_.authFailures;
        }
        pushResult(command, authenticated_ ? kOk : kAuthRequired);
        return;
    }
    if (!authenticated_) {
        pushResult(command, kAuthRequired);
        return;
    }

    if (command == kList && data.size() == 7) {
        if (sending_) {
            pushResult(command, kBusy);
            return;
        }
        const uint32_t afterKey = getU32(data, 1);
        const uint16_t limit = static_cast<uint8_t>(data[5]) | (static_cast<uint8_t>(data[6]) << 8);
        const size_t take = std::min<size_t>(limit == 0 ? kMaxListLimit : limit, kMaxListLimit);
        toSend_.clear();
        size_t matching = 0;
        for (uint32_t key : queue_.pendingKeys()) {
            if (key > afterKey) {
                ++matching;
                if (toSend_.size() < take) {
                    toSend_.push_back(key);
                }
            }
        }
        remaining_ = clampU16(matching - toSend_.size());
        lastKey_ = toSend_.empty() ? afterKey : toSend_.back();
        position_ = 0;
        sent_ = untimed_ = 0;
        body_.clear();
        listing_ = sending_ = true;
        return;
    }
    if (command == kResend && data.size() == 5) {
        if (sending_) {
            pushResult(command, kBusy);
            return;
        }
        toSend_.assign(1, getU32(data, 1));
        position_ = 0;
        sent_ = untimed_ = 0;
        body_.clear();
        listing_ = false;
        sending_ = true;
        return;
    }
    if ((command == kReceived || command == kConfirm) && data.size() == 5 + kUidDigestBytes) {
        handleReceipt(command, getU32(data, 1), data.substr(5));
        return;
    }
    pushResult(command, kBadCommand);
}

void Peripheral::handleReceipt(uint8_t command, uint32_t key, const std::string& digest) {
    TelemetryRecord record;
    if (!queue_.readRecord(key, record)) {
        pushResult(command, kNotFound, key);  // already delivered over Wi-Fi or confirmed earlier
        return;
    }
    // Keys restart after a reboot with an empty queue, so the key alone does not identify a message.
    if (!constantTimeEquals(digest, uidDigest(record.messageUid))) {
        pushResult(command, kMismatch, key);
        return;
    }
    if (command == kReceived) {
        ++stats_.receivedAcks;
        pushResult(command, kOk, key);
        return;
    }
    if (!queue_.remove(key)) {
        pushResult(command, kIoError, key);
        return;
    }
    ++stats_.confirmed;
    pushResult(command, kOk, key);
}

// Loads the next readable record into body_. Returns false when the list is exhausted.
bool Peripheral::prepareNextRecord() {
    while (position_ < toSend_.size()) {
        const uint32_t key = toSend_[position_++];
        TelemetryRecord record;
        if (!queue_.readRecord(key, record)) {
            if (!listing_) {
                pushResult(kResend, kNotFound, key);
            }
            continue;  // delivered over Wi-Fi in the meantime, or corrupted (handled by peekOldest)
        }
        if (record.collectedAtEpoch == 0) {
            ++untimed_;  // the collection time is unknown until NTP and must not be invented
            if (!listing_) {
                pushResult(kResend, kNotFound, key);
            }
            continue;
        }
        body_ = buildTelemetryPayload(record, deviceUid_, "android_sync");
        putU32(body_, crc32(body_));
        bodyKey_ = key;
        chunk_ = 0;
        return true;
    }
    return false;
}

bool Peripheral::pump(const FrameSink& send) {
    if (!connected_) {
        return false;
    }
    if (!results_.empty()) {
        if (send(results_.front())) {
            results_.pop_front();
        }
        return !results_.empty() || sending_;
    }
    if (!sending_) {
        return false;
    }
    if (body_.empty() && !prepareNextRecord()) {
        if (!listing_) {
            sending_ = false;
            return !results_.empty();
        }
        std::string end;
        end.push_back(static_cast<char>(kListEnd));
        putU16(end, sent_);
        putU16(end, remaining_);
        putU32(end, lastKey_);
        putU16(end, untimed_);
        if (send(end)) {
            sending_ = false;
        }
        return sending_;
    }

    // The chunk size is derived again for every record because the MTU may change after connecting.
    const size_t part = maxFrame_ - kChunkHeader;
    const size_t count = (body_.size() + part - 1) / part;
    std::string frame;
    frame.push_back(static_cast<char>(kChunk));
    putU32(frame, bodyKey_);
    frame.push_back(static_cast<char>(chunk_));
    frame.push_back(static_cast<char>(count));
    frame += body_.substr(chunk_ * part, part);
    if (send(frame) && ++chunk_ == count) {
        body_.clear();
        ++sent_;
        ++stats_.sentRecords;
    }
    return true;
}

}  // namespace mule
}  // namespace iot
