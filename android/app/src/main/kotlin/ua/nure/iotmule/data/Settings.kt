package ua.nure.iotmule.data

import android.content.Context
import android.content.SharedPreferences
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.io.IOException
import java.security.KeyStore
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import ua.nure.iotmule.core.CredentialStore
import ua.nure.iotmule.core.ServerSettings

/** AES-GCM with a key that never leaves the Android Keystore. */
object SecretBox {
    private const val ALIAS = "iot-mule"
    private const val TRANSFORMATION = "AES/GCM/NoPadding"

    @Synchronized
    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
            init(
                KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .build(),
            )
        }.generateKey()
    }

    fun encrypt(data: ByteArray): String {
        val cipher = Cipher.getInstance(TRANSFORMATION).apply { init(Cipher.ENCRYPT_MODE, key()) }
        return Base64.encodeToString(cipher.iv + cipher.doFinal(data), Base64.NO_WRAP)
    }

    fun decrypt(text: String): ByteArray {
        val data = Base64.decode(text, Base64.NO_WRAP)
        val cipher = Cipher.getInstance(TRANSFORMATION).apply { init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, data, 0, 12)) }
        return cipher.doFinal(data, 12, data.size - 12)
    }
}

/**
 * Server address and account. There are no built-in values: the user enters them on the first start.
 * File and key names must not change, otherwise an update of the application would lose the account.
 */
class SettingsStore(context: Context) : CredentialStore {
    private val prefs = context.getSharedPreferences("server", Context.MODE_PRIVATE)

    val clientIdentifier: String
        get() = prefs.getString("client", null)
            ?: "android-${UUID.randomUUID().toString().take(8)}".also { prefs.edit().putString("client", it).apply() }

    override fun load() = ServerSettings(
        prefs.getString("url", "").orEmpty(),
        prefs.getString("username", "").orEmpty(),
        prefs.getString("password", null)?.let { runCatching { String(SecretBox.decrypt(it)) }.getOrNull() }.orEmpty(),
    )

    // commit() and not apply(): "signed in" is shown only after the account is really on the disk.
    override fun save(settings: ServerSettings) = write {
        putString("url", settings.apiUrl)
        putString("username", settings.username)
        putString("password", SecretBox.encrypt(settings.password.toByteArray()))
    }

    override fun clearAccount() = write { remove("username"); remove("password") }

    override var problem: String?
        get() = prefs.getString("problem", null)
        set(value) = write { putString("problem", value) }

    private fun write(change: SharedPreferences.Editor.() -> Unit) {
        if (!prefs.edit().apply(change).commit()) throw IOException("The settings could not be saved. Check the free storage space.")
    }
}
