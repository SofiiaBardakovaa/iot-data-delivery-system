// Minimal file-system abstraction used by the persistent message queue.
// Firmware: LittleFS implementation (src/storage_manager.cpp).
// Unit tests: in-memory implementation (memory_file_store.h).
#pragma once

#include <string>
#include <vector>

namespace iot {

class IFileStore {
public:
    virtual ~IFileStore() = default;

    virtual bool ensureDir(const std::string& dir) = 0;
    // Lists plain file names (without directory) inside `dir`.
    virtual bool list(const std::string& dir, std::vector<std::string>& names) = 0;
    virtual bool exists(const std::string& path) = 0;
    virtual bool read(const std::string& path, std::string& out) = 0;
    // Writes `path + ".tmp"` completely and then renames it to `path`, so a
    // power loss never leaves a half-written record under the final name.
    virtual bool writeAtomic(const std::string& path, const std::string& data) = 0;
    virtual bool remove(const std::string& path) = 0;
    virtual bool rename(const std::string& from, const std::string& to) = 0;
};

}  // namespace iot
