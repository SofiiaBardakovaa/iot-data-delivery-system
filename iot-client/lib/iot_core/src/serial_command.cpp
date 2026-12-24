#include "serial_command.h"

#include <algorithm>
#include <cctype>

#include "device_config.h"

namespace iot {

namespace {

std::string trim(const std::string& text) {
    size_t begin = 0;
    size_t end = text.size();
    while (begin < end && std::isspace(static_cast<unsigned char>(text[begin]))) ++begin;
    while (end > begin && std::isspace(static_cast<unsigned char>(text[end - 1]))) --end;
    return text.substr(begin, end - begin);
}

bool startsWith(const std::string& text, const char* prefix) {
    return text.rfind(prefix, 0) == 0;
}

bool isPlainCommand(const std::string& line) {
    for (const char* command : {"help", "?", "status", "sensors", "queue", "sync", "reboot", "ble", "ble pairing",
                                "diag switch", "diag switch on", "diag switch off", "sim sensor none",
                                "sim sensor temp", "sim sensor light", "sim sensor both"}) {
        if (line == command) return true;
    }
    return false;
}

}  // namespace

bool parseConfigSet(const std::string& args, std::string& key, std::string& value) {
    if (!startsWith(args, "set ")) {
        return false;
    }
    const std::string rest = trim(args.substr(4));
    const size_t space = rest.find(' ');
    key = rest.substr(0, space);
    value = space == std::string::npos ? std::string() : trim(rest.substr(space + 1));
    return true;
}

std::string redactCommandForEcho(const std::string& line) {
    if (isPlainCommand(line)) {
        return line;
    }
    if (startsWith(line, "config")) {
        const std::string args = trim(line.substr(6));
        for (const char* command : {"", "show", "set", "validate", "save", "discard", "reset"}) {
            if (args == command) return line;
        }
        std::string key;
        std::string value;
        if (parseConfigSet(args, key, value)) {
            const auto& keys = configKeys();
            if (std::find(keys.begin(), keys.end(), key) == keys.end()) {
                return "config set [unknown key and value hidden]";
            }
            if (isSecretKey(key) && !value.empty()) {
                return "config set " + key + " " + kSecretMask;
            }
            return line;
        }
    }
    return "[unrecognized input hidden]";
}

}  // namespace iot
