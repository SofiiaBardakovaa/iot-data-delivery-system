package ua.nure.iotmule.data

import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Index
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.RoomDatabase
import kotlinx.coroutines.flow.Flow
import ua.nure.iotmule.core.MessageState
import ua.nure.iotmule.core.MessageStore
import ua.nure.iotmule.core.StoredMessage

@Entity(tableName = "messages", indices = [Index("deviceUid", "state")])
data class MessageRow(
    /** The primary key makes a second copy of the same message impossible. */
    @PrimaryKey val messageUid: String,
    val deviceUid: String,
    val deviceKey: Long,
    val payload: String,
    val state: MessageState,
    val confirmedToDevice: Boolean,
    val error: String?,
    val storedAt: Long,
) {
    fun toModel() = StoredMessage(messageUid, deviceUid, deviceKey, payload, state, confirmedToDevice, error)
}

/** Device known from its QR label; the key is encrypted by [SecretBox]. */
@Entity(tableName = "devices")
data class DeviceRow(@PrimaryKey val uid: String, val encryptedKey: String)

data class DeviceCounters(val uid: String, val pending: Int, val awaitingDevice: Int, val rejected: Int, val done: Int)

@Dao
interface MuleDao {
    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun insert(row: MessageRow): Long

    @Query("SELECT DISTINCT deviceUid FROM messages WHERE state = 'PENDING' ORDER BY deviceUid")
    suspend fun devicesWithPending(): List<String>

    @Query("SELECT * FROM messages WHERE deviceUid = :uid AND state = 'PENDING' ORDER BY storedAt, deviceKey LIMIT :limit")
    suspend fun pending(uid: String, limit: Int): List<MessageRow>

    @Query("UPDATE messages SET state = 'SYNCED', error = NULL WHERE messageUid IN (:uids)")
    suspend fun markSynced(uids: List<String>)

    @Query("UPDATE messages SET state = 'REJECTED', error = :error WHERE messageUid = :uid")
    suspend fun markRejected(uid: String, error: String)

    @Query("SELECT * FROM messages WHERE deviceUid = :uid AND state = 'SYNCED' AND confirmedToDevice = 0 ORDER BY deviceKey")
    suspend fun awaitingDeviceConfirmation(uid: String): List<MessageRow>

    @Query("UPDATE messages SET confirmedToDevice = 1 WHERE messageUid = :uid")
    suspend fun markConfirmedToDevice(uid: String)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun saveDevice(device: DeviceRow)

    @Query("SELECT * FROM devices WHERE uid = :uid")
    suspend fun device(uid: String): DeviceRow?

    @Query(
        """SELECT d.uid AS uid,
            COALESCE(SUM(m.state = 'PENDING'), 0) AS pending,
            COALESCE(SUM(m.state = 'SYNCED' AND m.confirmedToDevice = 0), 0) AS awaitingDevice,
            COALESCE(SUM(m.state = 'REJECTED'), 0) AS rejected,
            COALESCE(SUM(m.state = 'SYNCED' AND m.confirmedToDevice = 1), 0) AS done
        FROM devices d LEFT JOIN messages m ON m.deviceUid = d.uid GROUP BY d.uid ORDER BY d.uid""",
    )
    fun counters(): Flow<List<DeviceCounters>>
}

@Database(entities = [MessageRow::class, DeviceRow::class], version = 1, exportSchema = false)
abstract class MuleDatabase : RoomDatabase() {
    abstract fun dao(): MuleDao
}

class RoomMessageStore(private val dao: MuleDao) : MessageStore {
    override suspend fun insertIfAbsent(message: StoredMessage) = dao.insert(
        MessageRow(
            message.messageUid, message.deviceUid, message.deviceKey, message.payload,
            message.state, message.confirmedToDevice, message.error, System.currentTimeMillis(),
        ),
    ) != -1L

    override suspend fun devicesWithPending() = dao.devicesWithPending()
    override suspend fun pending(deviceUid: String, limit: Int) = dao.pending(deviceUid, limit).map(MessageRow::toModel)
    override suspend fun markSynced(messageUids: List<String>) = dao.markSynced(messageUids)
    override suspend fun markRejected(messageUid: String, error: String) = dao.markRejected(messageUid, error)
    override suspend fun awaitingDeviceConfirmation(deviceUid: String) = dao.awaitingDeviceConfirmation(deviceUid).map(MessageRow::toModel)
    override suspend fun markConfirmedToDevice(messageUid: String) = dao.markConfirmedToDevice(messageUid)
}
