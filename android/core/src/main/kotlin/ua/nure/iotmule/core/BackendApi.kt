package ua.nure.iotmule.core

import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.net.URLEncoder
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put

/** The server answered with an error status; [code] tells whether repeating can help. */
open class ApiException(val code: Int, message: String) : IOException(message) {
    val retryable get() = code >= 500 || code == 408 || code == 429
}

/** The server refused the account itself: a wrong password (401) or a blocked user (403). */
class AccountRejectedException(code: Int, message: String) : ApiException(code, message)

data class UploadResult(val messageUid: String, val outcome: String, val error: String?, val telemetryId: String?)

/** Existing endpoints used by the Data Mule; see app/api/v1/sync.py and telemetry.py. */
interface BackendApi {
    suspend fun login(username: String, password: String)
    suspend fun createSession(deviceUid: String, clientIdentifier: String): String
    suspend fun upload(sessionId: String, payloads: List<String>): List<UploadResult>
    suspend fun acknowledge(telemetryId: String)
    suspend fun completeSession(sessionId: String, status: String, error: String?)
}

/** `baseUrl` includes the API prefix, for example http://192.168.0.10:8000/api/v1 */
class HttpBackendApi(baseUrl: String, private val timeoutMs: Int = 10_000) : BackendApi {
    private val base = baseUrl.trimEnd('/')
    private var token: String? = null

    override suspend fun login(username: String, password: String) {
        val body = buildJsonObject { put("username", username); put("password", password) }
        val answer = try {
            post("/auth/login", body)
        } catch (failure: ApiException) {
            throw when (failure.code) {
                401, 422 -> AccountRejectedException(401, "Incorrect username or password.")
                403 -> AccountRejectedException(403, failure.message.orEmpty())
                404, 405 -> IOException("No IoT server was found at this address. Check the address and the port.")
                else -> failure
            }
        }
        token = answer.text("access_token") ?: throw IOException("The server returned an unexpected response.")
    }

    override suspend fun createSession(deviceUid: String, clientIdentifier: String): String =
        post("/sync/sessions", buildJsonObject { put("device_uid", deviceUid); put("client_identifier", clientIdentifier) })
            .getValue("id").jsonPrimitive.content

    override suspend fun upload(sessionId: String, payloads: List<String>): List<UploadResult> {
        val body = buildJsonObject { put("messages", JsonArray(payloads.map(Json::parseToJsonElement))) }
        return post("/sync/sessions/${encode(sessionId)}/messages", body).getValue("results").jsonArray.map { item ->
            val result = item.jsonObject
            UploadResult(
                messageUid = result.text("message_uid").orEmpty(),
                outcome = result.text("outcome").orEmpty(),
                error = result.text("error"),
                telemetryId = (result["telemetry"] as? JsonObject)?.text("id"),
            )
        }
    }

    override suspend fun acknowledge(telemetryId: String) {
        post("/telemetry/${encode(telemetryId)}/ack", buildJsonObject { put("note", "Android Data Mule confirmed delivery") })
    }

    override suspend fun completeSession(sessionId: String, status: String, error: String?) {
        post("/sync/sessions/${encode(sessionId)}/complete", buildJsonObject {
            put("status", status)
            if (error != null) put("error_description", error.take(1000))
        })
    }

    private fun encode(value: String) = URLEncoder.encode(value, "UTF-8")
    private fun JsonObject.text(name: String) = (get(name) as? JsonPrimitive)?.contentOrNull

    private suspend fun post(path: String, body: JsonElement): JsonObject = withContext(Dispatchers.IO) {
        val connection = URI(base + path).toURL().openConnection() as HttpURLConnection
        try {
            connection.requestMethod = "POST"
            connection.connectTimeout = timeoutMs
            connection.readTimeout = timeoutMs
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", "application/json")
            connection.setRequestProperty("Accept", "application/json")
            token?.let { connection.setRequestProperty("Authorization", "Bearer $it") }
            connection.outputStream.use { it.write(body.toString().toByteArray()) }

            val code = connection.responseCode
            val text = (if (code < 400) connection.inputStream else connection.errorStream)?.use { it.readBytes().decodeToString() }.orEmpty()
            val json = runCatching { Json.parseToJsonElement(text).jsonObject }.getOrNull()
            if (code !in 200..299) throw ApiException(code, (json?.get("error") as? JsonObject)?.text("message") ?: "HTTP $code")
            json ?: throw IOException("The server returned an unexpected response.")
        } finally {
            connection.disconnect()
        }
    }
}
