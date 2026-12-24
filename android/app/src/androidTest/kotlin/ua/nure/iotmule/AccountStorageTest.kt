package ua.nure.iotmule

import android.content.Context
import android.content.ContextWrapper
import android.content.SharedPreferences
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import ua.nure.iotmule.core.ServerSettings
import ua.nure.iotmule.data.SettingsStore
import ua.nure.iotmule.ui.MainActivity

/** Needs a phone or an emulator. Uses its own preferences file, the real account is not touched. */
@RunWith(AndroidJUnit4::class)
class AccountStorageTest {
    private val context = object : ContextWrapper(InstrumentationRegistry.getInstrumentation().targetContext) {
        override fun getSharedPreferences(name: String, mode: Int): SharedPreferences = super.getSharedPreferences("test-$name", mode)
    }
    private val raw get() = context.getSharedPreferences("server", Context.MODE_PRIVATE)

    @After fun clean() { raw.edit().clear().commit() }

    @Test fun accountIsRestoredAndThePasswordIsEncrypted() {
        SettingsStore(context).save(ServerSettings("http://10.0.0.5:8000/api/v1", "operator", "top-secret"))
        val restored = SettingsStore(context).load()
        assertTrue(restored.complete)
        assertEquals("top-secret", restored.password)
        assertFalse(raw.all.values.any { it.toString().contains("top-secret") })
    }

    @Test fun signOutKeepsOnlyTheAddress() {
        val store = SettingsStore(context)
        store.save(ServerSettings("http://10.0.0.5:8000/api/v1", "operator", "top-secret"))
        store.clearAccount()
        assertEquals("http://10.0.0.5:8000/api/v1", store.load().apiUrl)
        assertFalse(store.load().complete)
        assertFalse(raw.contains("password"))
    }

    @Test fun applicationStartsAndSurvivesRecreation() {
        ActivityScenario.launch(MainActivity::class.java).use { it.recreate() }
    }
}
