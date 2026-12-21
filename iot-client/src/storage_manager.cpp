#include "storage_manager.h"

#include <LittleFS.h>

// ---------------------------------------------------------------------------
// LittleFsStore
// ---------------------------------------------------------------------------

bool LittleFsStore::ensureDir(const std::string& dir) {
    return LittleFS.exists(dir.c_str()) || LittleFS.mkdir(dir.c_str());
}

bool LittleFsStore::list(const std::string& dir, std::vector<std::string>& names) {
    names.clear();
    File root = LittleFS.open(dir.c_str());
    if (!root || !root.isDirectory()) {
        return false;
    }
    File entry = root.openNextFile();
    while (entry) {
        if (!entry.isDirectory()) {
            std::string name = entry.name();
            const size_t slash = name.find_last_of('/');
            if (slash != std::string::npos) {
                name = name.substr(slash + 1);  // older cores return the full path
            }
            names.push_back(name);
        }
        entry.close();
        entry = root.openNextFile();
    }
    root.close();
    return true;
}

bool LittleFsStore::exists(const std::string& path) {
    return LittleFS.exists(path.c_str());
}

bool LittleFsStore::read(const std::string& path, std::string& out) {
    File f = LittleFS.open(path.c_str(), "r");
    if (!f) {
        return false;
    }
    const size_t size = f.size();
    if (size == 0 || size > 2048) {  // a record is ~250 bytes
        f.close();
        return false;
    }
    out.resize(size);
    const size_t got = f.read(reinterpret_cast<uint8_t*>(&out[0]), size);
    f.close();
    return got == size;
}

bool LittleFsStore::writeAtomic(const std::string& path, const std::string& data) {
    const std::string tmp = path + ".tmp";
    File f = LittleFS.open(tmp.c_str(), "w");
    if (!f) {
        return false;
    }
    const size_t written = f.write(reinterpret_cast<const uint8_t*>(data.data()), data.size());
    f.close();
    if (written != data.size()) {
        LittleFS.remove(tmp.c_str());
        return false;
    }
    // LittleFS rename is atomic and replaces an existing file.
    if (LittleFS.rename(tmp.c_str(), path.c_str())) {
        return true;
    }
    // Fallback for VFS layers that refuse to overwrite: the .tmp copy stays on
    // flash until the rename succeeds, and MessageQueue::begin() promotes it
    // if power is lost in between.
    LittleFS.remove(path.c_str());
    return LittleFS.rename(tmp.c_str(), path.c_str());
}

bool LittleFsStore::remove(const std::string& path) {
    return LittleFS.remove(path.c_str());
}

bool LittleFsStore::rename(const std::string& from, const std::string& to) {
    return LittleFS.rename(from.c_str(), to.c_str());
}

// ---------------------------------------------------------------------------
// StorageManager
// ---------------------------------------------------------------------------

bool StorageManager::begin(size_t capacity) {
    queue_.setCapacity(capacity);

    mounted_ = LittleFS.begin(false);
    if (!mounted_) {
        // Only an unformatted / unmountable partition reaches this point, so no
        // readable data can be lost by formatting it.
        Serial.println("[STORAGE] LittleFS mount failed -> formatting partition (first boot?)");
        mounted_ = LittleFS.begin(true);
    }
    if (!mounted_) {
        Serial.println("[STORAGE] FATAL: LittleFS unavailable, telemetry cannot be buffered");
        return false;
    }
    if (!queue_.begin()) {
        Serial.println("[STORAGE] ERROR: cannot read queue directories");
        return false;
    }
    Serial.printf("[STORAGE] LittleFS mounted: %u/%u bytes used\n", static_cast<unsigned>(usedBytes()),
                  static_cast<unsigned>(totalBytes()));
    Serial.printf("[STORAGE] Recovered %u pending message(s) from flash (rejected: %u, quarantined: %u)\n",
                  static_cast<unsigned>(queue_.size()), static_cast<unsigned>(queue_.rejectedCount()),
                  static_cast<unsigned>(queue_.quarantinedCount()));
    return true;
}

size_t StorageManager::totalBytes() const {
    return mounted_ ? LittleFS.totalBytes() : 0;
}

size_t StorageManager::usedBytes() const {
    return mounted_ ? LittleFS.usedBytes() : 0;
}

void StorageManager::printInfo(Print& out) {
    out.printf("  LittleFS        : %s, %u/%u bytes used\n", mounted_ ? "mounted" : "NOT MOUNTED",
               static_cast<unsigned>(usedBytes()), static_cast<unsigned>(totalBytes()));
    out.printf("  queue           : %u pending / capacity %u\n", static_cast<unsigned>(queue_.size()),
               static_cast<unsigned>(queue_.capacity()));
    out.printf("  rejected (/rej) : %u, quarantined (/bad): %u\n", static_cast<unsigned>(queue_.rejectedCount()),
               static_cast<unsigned>(queue_.quarantinedCount()));
}
