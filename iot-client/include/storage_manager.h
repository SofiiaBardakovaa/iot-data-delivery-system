// LittleFS-backed persistent telemetry queue.
#pragma once

#include <Arduino.h>

#include "file_store.h"
#include "message_queue.h"

class LittleFsStore : public iot::IFileStore {
public:
    bool ensureDir(const std::string& dir) override;
    bool list(const std::string& dir, std::vector<std::string>& names) override;
    bool exists(const std::string& path) override;
    bool read(const std::string& path, std::string& out) override;
    bool writeAtomic(const std::string& path, const std::string& data) override;
    bool remove(const std::string& path) override;
    bool rename(const std::string& from, const std::string& to) override;
};

class StorageManager {
public:
    StorageManager() : queue_(store_, 500) {}

    // Mounts LittleFS (formats it only if it cannot be mounted at all, e.g. on
    // the very first boot) and restores the queue index from flash.
    bool begin(size_t capacity);

    bool mounted() const { return mounted_; }
    iot::MessageQueue& queue() { return queue_; }

    size_t totalBytes() const;
    size_t usedBytes() const;
    void printInfo(Print& out);

private:
    LittleFsStore store_;
    iot::MessageQueue queue_;
    bool mounted_ = false;
};
