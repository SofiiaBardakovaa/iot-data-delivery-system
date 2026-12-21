#include "delivery_policy.h"

namespace iot {

SubmitOutcome classifySubmitResponse(int httpCode, bool bodyValid, bool isDuplicate) {
    if (httpCode <= 0) {
        return SubmitOutcome::Transient;
    }
    if (httpCode == 201) {
        // A 201 without a readable body cannot be confirmed; retrying is safe
        // because the backend deduplicates by message_uid.
        return bodyValid && !isDuplicate ? SubmitOutcome::Accepted : SubmitOutcome::Transient;
    }
    if (httpCode == 200) {
        return bodyValid && isDuplicate ? SubmitOutcome::Duplicate : SubmitOutcome::Transient;
    }
    switch (httpCode) {
        case 401:
            return SubmitOutcome::AuthRequired;
        case 400:
        case 422:
            return SubmitOutcome::PermanentReject;
        case 408:
        case 429:
            return SubmitOutcome::Transient;
        default:
            break;
    }
    if (httpCode >= 500) {
        return SubmitOutcome::Transient;
    }
    // 403, 404, 409 and any other unexpected status (e.g. 405 for a wrong
    // URL) are configuration problems: never drop data because of them.
    return SubmitOutcome::DeviceBlocked;
}

AckOutcome classifyAckResponse(int httpCode) {
    switch (httpCode) {
        case 200:
            return AckOutcome::Acknowledged;
        case 401:
            return AckOutcome::AuthRequired;
        case 403:
            return AckOutcome::DeviceBlocked;
        default:
            return AckOutcome::Transient;
    }
}

const char* submitOutcomeName(SubmitOutcome outcome) {
    switch (outcome) {
        case SubmitOutcome::Accepted: return "accepted";
        case SubmitOutcome::Duplicate: return "duplicate";
        case SubmitOutcome::AuthRequired: return "auth_required";
        case SubmitOutcome::DeviceBlocked: return "device_blocked";
        case SubmitOutcome::PermanentReject: return "permanent_reject";
        case SubmitOutcome::Transient: return "transient_error";
    }
    return "unknown";
}

const char* ackOutcomeName(AckOutcome outcome) {
    switch (outcome) {
        case AckOutcome::Acknowledged: return "acknowledged";
        case AckOutcome::AuthRequired: return "auth_required";
        case AckOutcome::DeviceBlocked: return "device_blocked";
        case AckOutcome::Transient: return "transient_error";
    }
    return "unknown";
}

}  // namespace iot
