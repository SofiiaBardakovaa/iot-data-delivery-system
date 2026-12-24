// Parsing and safe echo of serial console commands. Pure C++, covered by host-side unit tests.
#pragma once

#include <string>

namespace iot {

// Splits the arguments of `config ...` when they have the form "set <key> [value]".
// The value may contain spaces and is trimmed. Returns false for any other sub-command.
bool parseConfigSet(const std::string& args, std::string& key, std::string& value);

// Text that may be printed as the echo of an entered line. Values of secret keys are masked.
// Input that is not a known command or configuration key is hidden: a typo such as
// `config set wifi_pas ...` or a password pasted on its own line must not reach the log.
std::string redactCommandForEcho(const std::string& line);

}  // namespace iot
