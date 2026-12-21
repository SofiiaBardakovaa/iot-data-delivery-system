// In-memory IFileStore used by host-side unit tests. Keeping the same object
// alive while creating a new MessageQueue simulates an ESP32 reboot (flash
// content survives, RAM state is lost). Fault injection flags allow testing
// I/O failures and interrupted writes.
#pragma once

#include <map>
#include <string>
#include <vector>

#include "file_store.h"

namespace iot {

class MemoryFileStore : public IFileStore {
public:
    std::map<std::string, std::string> files;  // full path -> content
    bool failWrites = false;

    bool ensureDir(const std::string&) override { return true; }

    bool list(const std::string& dir, std::vector<std::string>& names) override {
        names.clear();
        const std::string prefix = dir + "/";
        for (const auto& kv : files) {
            if (kv.first.rfind(prefix, 0) == 0 && kv.first.find('/', prefix.size()) == std::string::npos) {
                names.push_back(kv.first.substr(prefix.size()));
            }
        }
        return true;
    }

    bool exists(const std::string& path) override { return files.count(path) != 0; }

    bool read(const std::string& path, std::string& out) override {
        auto it = files.find(path);
        if (it == files.end()) {
            return false;
        }
        out = it->second;
        return true;
    }

    bool writeAtomic(const std::string& path, const std::string& data) override {
        if (failWrites) {
            return false;
        }
        files[path] = data;
        return true;
    }

    bool remove(const std::string& path) override { return files.erase(path) != 0; }

    bool rename(const std::string& from, const std::string& to) override {
        auto it = files.find(from);
        if (it == files.end()) {
            return false;
        }
        files[to] = it->second;
        files.erase(from);
        return true;
    }
};

}  // namespace iot
