package ua.nure.iotmule.core

enum class MessageState { PENDING, SYNCED, REJECTED }

/** One message carried by the phone. `payload` is the unchanged JSON object produced by the ESP32. */
data class StoredMessage(
    val messageUid: String,
    val deviceUid: String,
    /** Position in the ESP32 queue, needed to confirm the delivery to the device. */
    val deviceKey: Long,
    val payload: String,
    val state: MessageState = MessageState.PENDING,
    /** The ESP32 has been told that the server stored the message. */
    val confirmedToDevice: Boolean = false,
    val error: String? = null,
)

/** Persistent storage of the phone: Room in the application, memory in tests. */
interface MessageStore {
    /** Returns false when the message is already known; the stored copy and its state stay unchanged. */
    suspend fun insertIfAbsent(message: StoredMessage): Boolean
    suspend fun devicesWithPending(): List<String>
    suspend fun pending(deviceUid: String, limit: Int): List<StoredMessage>
    suspend fun markSynced(messageUids: List<String>)
    suspend fun markRejected(messageUid: String, error: String)
    /** Messages stored by the server whose delivery the ESP32 does not know about yet. */
    suspend fun awaitingDeviceConfirmation(deviceUid: String): List<StoredMessage>
    suspend fun markConfirmedToDevice(messageUid: String)
}

class InMemoryMessageStore : MessageStore {
    private val rows = LinkedHashMap<String, StoredMessage>()
    val all: List<StoredMessage> get() = synchronized(rows) { rows.values.toList() }

    private fun update(uid: String, change: (StoredMessage) -> StoredMessage) = synchronized(rows) { rows[uid]?.let { rows[uid] = change(it) }; Unit }

    override suspend fun insertIfAbsent(message: StoredMessage) = synchronized(rows) { rows.putIfAbsent(message.messageUid, message) == null }
    override suspend fun devicesWithPending() = all.filter { it.state == MessageState.PENDING }.map { it.deviceUid }.distinct()
    override suspend fun pending(deviceUid: String, limit: Int) =
        all.filter { it.deviceUid == deviceUid && it.state == MessageState.PENDING }.take(limit)
    override suspend fun markSynced(messageUids: List<String>) = messageUids.forEach { uid -> update(uid) { it.copy(state = MessageState.SYNCED, error = null) } }
    override suspend fun markRejected(messageUid: String, error: String) = update(messageUid) { it.copy(state = MessageState.REJECTED, error = error) }
    override suspend fun awaitingDeviceConfirmation(deviceUid: String) =
        all.filter { it.deviceUid == deviceUid && it.state == MessageState.SYNCED && !it.confirmedToDevice }
    override suspend fun markConfirmedToDevice(messageUid: String) = update(messageUid) { it.copy(confirmedToDevice = true) }
}
