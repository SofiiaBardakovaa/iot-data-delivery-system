// Interpretation of backend HTTP responses (derived from app/api/v1/telemetry.py).
//
//   POST /api/v1/telemetry
//     201 + {"status":"accepted","is_duplicate":false}  -> new record stored
//     200 + {"status":"duplicate","is_duplicate":true}  -> message_uid already stored
//     401 unauthorized (missing / expired JWT)
//     403 forbidden (role / device ownership / blocked account)
//     404 unknown device_uid
//     409 device deactivated or message_uid owned by another device
//     400 / 422 payload rejected by validation
//     5xx database / internal error
//
//   POST /api/v1/telemetry/{id}/ack
//     200 {"already_acknowledged": false|true}
#pragma once

namespace iot {

enum class SubmitOutcome {
    Accepted,         // 201: stored on the server for the first time
    Duplicate,        // 200 + is_duplicate: stored earlier (previous attempt lost its response)
    AuthRequired,     // 401: obtain a new JWT and retry the same message
    DeviceBlocked,    // 403/404/409/unexpected 4xx: configuration problem, keep data, pause
    PermanentReject,  // 400/422: the payload itself can never be accepted
    Transient,        // network error, timeout, 408/429/5xx, unparsable 2xx: retry with backoff
};

enum class AckOutcome {
    Acknowledged,   // 200 (including already_acknowledged == true)
    AuthRequired,   // 401
    DeviceBlocked,  // 403
    Transient,      // anything else: keep the message, retry later (re-POST is idempotent)
};

// httpCode <= 0 means a transport-level error reported by the HTTP client
// (connection refused, timeout, DNS failure...).
// bodyValid: the response body was parsed and has the documented fields.
SubmitOutcome classifySubmitResponse(int httpCode, bool bodyValid, bool isDuplicate);

AckOutcome classifyAckResponse(int httpCode);

const char* submitOutcomeName(SubmitOutcome outcome);
const char* ackOutcomeName(AckOutcome outcome);

// True when the message is already stored on the backend and the local copy
// can be released (after the optional ACK step).
inline bool isStoredOnServer(SubmitOutcome o) {
    return o == SubmitOutcome::Accepted || o == SubmitOutcome::Duplicate;
}

}  // namespace iot
