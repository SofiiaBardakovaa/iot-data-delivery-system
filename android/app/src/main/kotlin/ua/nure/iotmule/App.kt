package ua.nure.iotmule

import android.app.Application
import android.content.Context
import androidx.room.Room
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import ua.nure.iotmule.ble.AndroidBleLink
import ua.nure.iotmule.ble.findDevice
import ua.nure.iotmule.core.AccountManager
import ua.nure.iotmule.core.ApiException
import ua.nure.iotmule.core.CollectReport
import ua.nure.iotmule.core.DeviceCollector
import ua.nure.iotmule.core.HttpBackendApi
import ua.nure.iotmule.core.NotSignedInException
import ua.nure.iotmule.core.Pairing
import ua.nure.iotmule.core.SyncEngine
import ua.nure.iotmule.core.SyncReport
import ua.nure.iotmule.data.DeviceRow
import ua.nure.iotmule.data.MuleDatabase
import ua.nure.iotmule.data.RoomMessageStore
import ua.nure.iotmule.data.SecretBox
import ua.nure.iotmule.data.SettingsStore

class App : Application() {
    private val settings by lazy { SettingsStore(this) }
    val account by lazy { AccountManager(settings) }
    val dao by lazy { Room.databaseBuilder(this, MuleDatabase::class.java, "mule.db").build().dao() }
    private val store by lazy { RoomMessageStore(dao) }
    private val syncMutex = Mutex() // shared by the button and the background worker

    suspend fun addDevice(pairing: Pairing) = dao.saveDevice(DeviceRow(pairing.deviceUid, SecretBox.encrypt(pairing.key)))

    suspend fun collect(deviceUid: String, onProgress: (Int) -> Unit): CollectReport {
        val row = dao.device(deviceUid) ?: throw IOException("Add the device using its QR code first.")
        val pairing = Pairing(row.uid, SecretBox.decrypt(row.encryptedKey))
        val report = AndroidBleLink.connect(this, findDevice(this, deviceUid)).use { DeviceCollector(store).collect(it, pairing, onProgress) }
        SyncWorker.schedule(this)
        return report
    }

    suspend fun synchronize(): SyncReport = syncMutex.withLock {
        account.withAccount { server ->
            SyncEngine(store, HttpBackendApi(server.apiUrl), settings.clientIdentifier).synchronize(server.username, server.password)
        }
    }

    suspend fun signIn(address: String, username: String, password: String) {
        account.signIn(address, username, password)
        SyncWorker.schedule(this) // messages collected earlier may be waiting for a working account
    }

    /** Devices and collected messages stay on the phone and are sent after the next sign-in. */
    suspend fun signOut() {
        SyncWorker.cancel(this)
        account.signOut()
    }
}

/** Runs when the Internet returns; WorkManager keeps the task after the application or phone restarts. */
class SyncWorker(context: Context, parameters: WorkerParameters) : CoroutineWorker(context, parameters) {
    override suspend fun doWork(): Result = try {
        val app = applicationContext as App
        // Repeating a refused password in the background is useless; the main screen asks to sign in again.
        if (app.account.session.value.problem != null) throw NotSignedInException()
        app.synchronize()
        Result.success()
    } catch (_: NotSignedInException) {
        Result.failure()
    } catch (failure: ApiException) {
        if (failure.retryable) Result.retry() else Result.failure() // e.g. a wrong password: the user must act
    } catch (_: IOException) {
        Result.retry()
    }

    companion object {
        fun schedule(context: Context) {
            val request = OneTimeWorkRequestBuilder<SyncWorker>()
                .setConstraints(Constraints(requiredNetworkType = NetworkType.CONNECTED))
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
                .build()
            WorkManager.getInstance(context).enqueueUniqueWork("sync", ExistingWorkPolicy.REPLACE, request)
        }

        fun cancel(context: Context) { WorkManager.getInstance(context).cancelUniqueWork("sync") }
    }
}
