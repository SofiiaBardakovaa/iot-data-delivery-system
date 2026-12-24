package ua.nure.iotmule.core

import java.io.IOException
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

data class SyncReport(val synced: Int, val duplicates: Int, val rejected: Int)

/**
 * Steps 8-12 of the Data Mule workflow. A message becomes SYNCED only after the server has both
 * stored and acknowledged it. After any failure it stays PENDING and is sent again with the same
 * message_uid; the server then answers "duplicate" instead of creating a second record.
 */
class SyncEngine(
    private val store: MessageStore,
    private val api: BackendApi,
    private val clientIdentifier: String,
    private val batchSize: Int = 50,
) {
    private val mutex = Mutex() // the button and the background worker must not run together

    suspend fun synchronize(username: String, password: String): SyncReport = mutex.withLock {
        var total = SyncReport(0, 0, 0)
        val devices = store.devicesWithPending()
        if (devices.isEmpty()) return total
        api.login(username, password)
        for (deviceUid in devices) {
            val report = synchronizeDevice(deviceUid)
            total = SyncReport(total.synced + report.synced, total.duplicates + report.duplicates, total.rejected + report.rejected)
        }
        total
    }

    private suspend fun synchronizeDevice(deviceUid: String): SyncReport {
        val session = api.createSession(deviceUid, clientIdentifier)
        var synced = 0; var duplicates = 0; var rejected = 0
        try {
            while (true) {
                val batch = store.pending(deviceUid, batchSize)
                if (batch.isEmpty()) break
                val sent = batch.map { it.messageUid }.toSet()
                val results = api.upload(session, batch.map { it.payload }).filter { it.messageUid in sent }
                for (result in results) {
                    if ((result.outcome == "accepted" || result.outcome == "duplicate") && result.telemetryId != null) {
                        api.acknowledge(result.telemetryId)
                        store.markSynced(listOf(result.messageUid))
                        synced++
                        if (result.outcome == "duplicate") duplicates++
                    } else if (result.outcome == "rejected") {
                        store.markRejected(result.messageUid, result.error ?: "Rejected by the server")
                        rejected++
                    }
                }
                // Protects against an endless loop if the server does not report some message.
                if (results.size < batch.size) throw IOException("The server did not confirm all messages.")
            }
        } catch (failure: IOException) {
            // Best effort: the original error matters more than an unfinished session record.
            runCatching { api.completeSession(session, if (synced > 0) "partial" else "failed", failure.message) }
            throw failure
        }
        api.completeSession(session, if (rejected > 0) "partial" else "completed", if (rejected > 0) "Messages rejected: $rejected" else null)
        return SyncReport(synced, duplicates, rejected)
    }
}
