package ua.nure.iotmule

import androidx.room.Room
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import ua.nure.iotmule.core.StoredMessage
import ua.nure.iotmule.data.MuleDatabase
import ua.nure.iotmule.data.RoomMessageStore
import ua.nure.iotmule.data.SecretBox

/** Needs a phone or an emulator: gradlew :app:connectedDebugAndroidTest */
@RunWith(AndroidJUnit4::class)
class RoomMessageStoreTest {
    private val database = Room.inMemoryDatabaseBuilder(InstrumentationRegistry.getInstrumentation().targetContext, MuleDatabase::class.java).build()
    private val store = RoomMessageStore(database.dao())

    @After fun close() = database.close()

    @Test fun messageLifecycleWithoutDuplicates() = runBlocking {
        val message = StoredMessage("uid-1", "NODE", 1, "{}")
        assertTrue(store.insertIfAbsent(message))
        assertFalse(store.insertIfAbsent(message))
        assertEquals(listOf("NODE"), store.devicesWithPending())
        store.markSynced(listOf("uid-1"))
        assertEquals(0, store.pending("NODE", 10).size)
        assertFalse("a second visit must not reset the state", store.insertIfAbsent(message))
        assertEquals(1, store.awaitingDeviceConfirmation("NODE").size)
        store.markConfirmedToDevice("uid-1")
        assertEquals(0, store.awaitingDeviceConfirmation("NODE").size)
    }

    @Test fun secretsAreEncryptedWithTheKeystore() {
        val secret = "0123456789abcdef".toByteArray()
        assertArrayEquals(secret, SecretBox.decrypt(SecretBox.encrypt(secret)))
        assertFalse(SecretBox.encrypt(secret) == SecretBox.encrypt(secret))
    }
}
