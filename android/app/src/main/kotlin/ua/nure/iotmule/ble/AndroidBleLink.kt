package ua.nure.iotmule.ble

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.BluetoothStatusCodes
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanFilter
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.os.Build
import android.os.ParcelUuid
import java.io.IOException
import java.util.UUID
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withTimeoutOrNull
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import ua.nure.iotmule.core.BleLink
import ua.nure.iotmule.core.MuleProtocol

private val SERVICE = UUID.fromString(MuleProtocol.SERVICE_UUID)
private val CLIENT_CONFIG = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")

/** Finds the ESP32 by the service UUID and, when the advertisement contains it, by its name. */
@SuppressLint("MissingPermission") // requested in MainActivity before every use
suspend fun findDevice(context: Context, deviceUid: String, timeoutMs: Long = 15_000): BluetoothDevice {
    val adapter = context.getSystemService(BluetoothManager::class.java)?.adapter
    if (adapter == null || !adapter.isEnabled) throw IOException("Bluetooth is off. Turn it on and try again.")
    val scanner = adapter.bluetoothLeScanner ?: throw IOException("BLE scanning is not available.")
    return withTimeoutOrNull(timeoutMs) {
        suspendCancellableCoroutine { continuation ->
            val callback = object : ScanCallback() {
                override fun onScanResult(callbackType: Int, result: ScanResult) {
                    // The firmware advertises the first 26 characters of device_uid; the full UID is checked after connecting.
                    val name = result.scanRecord?.deviceName
                    if (name != null && name != deviceUid.take(26)) return
                    if (continuation.isActive) {
                        scanner.stopScan(this)
                        continuation.resume(result.device)
                    }
                }
                override fun onScanFailed(errorCode: Int) {
                    if (continuation.isActive) continuation.resumeWithException(IOException("BLE scan failed ($errorCode)."))
                }
            }
            continuation.invokeOnCancellation { scanner.stopScan(callback) }
            scanner.startScan(
                listOf(ScanFilter.Builder().setServiceUuid(ParcelUuid(SERVICE)).build()),
                ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(),
                callback,
            )
        }
    } ?: throw IOException("Device “$deviceUid” was not found nearby. The ESP32 enables BLE only when it has no Wi-Fi network.")
}

/** GATT connection. Android allows one operation at a time, so every call waits for the previous one. */
@SuppressLint("MissingPermission")
class AndroidBleLink private constructor() : BleLink, AutoCloseable {
    override val frames = Channel<ByteArray>(Channel.UNLIMITED)
    private val mutex = Mutex()
    private lateinit var gatt: BluetoothGatt
    @Volatile private var operation: CompletableDeferred<ByteArray>? = null
    private val connected = CompletableDeferred<Unit>()

    private val callback = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(g: BluetoothGatt, status: Int, newState: Int) {
            if (newState == BluetoothProfile.STATE_CONNECTED && status == BluetoothGatt.GATT_SUCCESS) {
                connected.complete(Unit)
            } else {
                val error = IOException("BLE connection lost (code $status).")
                connected.completeExceptionally(error)
                operation?.completeExceptionally(error)
                frames.close(error)
            }
        }
        override fun onMtuChanged(g: BluetoothGatt, mtu: Int, status: Int) = finish(BluetoothGatt.GATT_SUCCESS) // a smaller MTU also works
        override fun onServicesDiscovered(g: BluetoothGatt, status: Int) = finish(status)
        override fun onDescriptorWrite(g: BluetoothGatt, d: BluetoothGattDescriptor, status: Int) = finish(status)
        override fun onCharacteristicWrite(g: BluetoothGatt, c: BluetoothGattCharacteristic, status: Int) = finish(status)
        override fun onCharacteristicRead(g: BluetoothGatt, c: BluetoothGattCharacteristic, value: ByteArray, status: Int) = finish(status, value)
        override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic, value: ByteArray) { frames.trySend(value) }

        // Callbacks without the value argument are used before Android 13.
        @Deprecated("Android 12 and older")
        @Suppress("DEPRECATION")
        override fun onCharacteristicRead(g: BluetoothGatt, c: BluetoothGattCharacteristic, status: Int) {
            if (Build.VERSION.SDK_INT < 33) finish(status, c.value ?: ByteArray(0))
        }
        @Deprecated("Android 12 and older")
        @Suppress("DEPRECATION")
        override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic) {
            if (Build.VERSION.SDK_INT < 33) frames.trySend(c.value.copyOf())
        }
    }

    private fun finish(status: Int, value: ByteArray = ByteArray(0)) {
        if (status == BluetoothGatt.GATT_SUCCESS) operation?.complete(value)
        else operation?.completeExceptionally(IOException("GATT error ($status)."))
    }

    private suspend fun perform(start: () -> Boolean): ByteArray = mutex.withLock {
        val result = CompletableDeferred<ByteArray>()
        operation = result
        if (frames.isClosedForSend) throw IOException("BLE connection lost.")
        if (!start()) throw IOException("The BLE operation could not be started.")
        withTimeoutOrNull(10_000) { result.await() } ?: throw IOException("The BLE device is not responding.")
    }

    private fun characteristic(uuid: String): BluetoothGattCharacteristic =
        gatt.getService(SERVICE)?.getCharacteristic(UUID.fromString(uuid)) ?: throw IOException("The device has no Data Mule service.")

    override suspend fun readInfo() = perform { gatt.readCharacteristic(characteristic(MuleProtocol.INFO_UUID)) }

    override suspend fun write(command: ByteArray) {
        val control = characteristic(MuleProtocol.CONTROL_UUID)
        perform {
            if (Build.VERSION.SDK_INT >= 33) {
                gatt.writeCharacteristic(control, command, BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT) == BluetoothStatusCodes.SUCCESS
            } else {
                @Suppress("DEPRECATION")
                control.value = command
                @Suppress("DEPRECATION")
                gatt.writeCharacteristic(control)
            }
        }
    }

    private suspend fun open(context: Context, device: BluetoothDevice) {
        gatt = device.connectGatt(context, false, callback, BluetoothDevice.TRANSPORT_LE) ?: throw IOException("Could not open GATT.")
        withTimeoutOrNull(15_000) { connected.await() } ?: throw IOException("The device did not accept the connection.")
        perform { gatt.requestMtu(247) }
        perform { gatt.discoverServices() }
        val data = characteristic(MuleProtocol.DATA_UUID)
        if (!gatt.setCharacteristicNotification(data, true)) throw IOException("BLE notifications are not available.")
        val descriptor = data.getDescriptor(CLIENT_CONFIG) ?: throw IOException("BLE notifications are not supported.")
        perform {
            if (Build.VERSION.SDK_INT >= 33) {
                gatt.writeDescriptor(descriptor, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE) == BluetoothStatusCodes.SUCCESS
            } else {
                @Suppress("DEPRECATION")
                descriptor.value = BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
                @Suppress("DEPRECATION")
                gatt.writeDescriptor(descriptor)
            }
        }
    }

    override fun close() {
        frames.close()
        if (::gatt.isInitialized) {
            gatt.disconnect()
            gatt.close()
        }
    }

    companion object {
        suspend fun connect(context: Context, device: BluetoothDevice): AndroidBleLink {
            val link = AndroidBleLink()
            try {
                link.open(context, device)
            } catch (failure: Throwable) {
                link.close()
                throw failure
            }
            return link
        }
    }
}
