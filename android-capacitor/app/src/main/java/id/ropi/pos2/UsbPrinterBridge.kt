package id.ropi.pos2

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.hardware.usb.UsbConstants
import android.hardware.usb.UsbDevice
import android.hardware.usb.UsbEndpoint
import android.hardware.usb.UsbInterface
import android.hardware.usb.UsbManager
import android.os.Build
import androidx.core.content.ContextCompat
import java.util.concurrent.atomic.AtomicBoolean

private const val USB_PERMISSION_ACTION = "id.ropi.pos2.USB_PERMISSION"
private const val USB_TIMEOUT_MS = 5_000
private const val USB_CHUNK_SIZE = 2_000

internal fun bulkOut(iface: UsbInterface): UsbEndpoint? =
    (0 until iface.endpointCount)
        .map(iface::getEndpoint)
        .firstOrNull {
            it.type == UsbConstants.USB_ENDPOINT_XFER_BULK &&
                it.direction == UsbConstants.USB_DIR_OUT
        }

internal fun printerInterface(device: UsbDevice): UsbInterface? {
    val interfaces = (0 until device.interfaceCount).map(device::getInterface)
    return interfaces.firstOrNull {
        it.interfaceClass == UsbConstants.USB_CLASS_PRINTER && bulkOut(it) != null
    } ?: interfaces.firstOrNull { bulkOut(it) != null }
}

internal fun printableUsbDevices(manager: UsbManager): List<UsbDevice> =
    manager.deviceList.values.filter { printerInterface(it) != null }

internal class UsbPrinterBridge(private val context: Context) {
    private val manager: UsbManager
        get() = context.getSystemService(Context.USB_SERVICE) as UsbManager

    private fun find(deviceId: Int?, vendorId: Int?, productId: Int?): UsbDevice? {
        val values = manager.deviceList.values
        return values.firstOrNull { deviceId != null && it.deviceId == deviceId }
            ?: values.firstOrNull {
                vendorId != null && productId != null &&
                    it.vendorId == vendorId && it.productId == productId
            }
    }

    fun list(): List<Map<String, Any?>> =
        printableUsbDevices(manager)
            .sortedBy { it.productName ?: it.deviceName ?: "" }
            .map { device ->
                mapOf(
                    "name" to (device.productName ?: device.deviceName ?: "Printer USB"),
                    "manufacturer" to (device.manufacturerName ?: ""),
                    "vendorId" to device.vendorId,
                    "productId" to device.productId,
                    "deviceId" to device.deviceId,
                    "hasPermission" to manager.hasPermission(device),
                )
            }

    fun requestPermission(deviceId: Int?, vendorId: Int?, productId: Int?, done: (String?) -> Unit) {
        val device = find(deviceId, vendorId, productId)
        if (device == null) {
            done("Printer USB tidak ditemukan.")
            return
        }
        if (manager.hasPermission(device)) {
            done(null)
            return
        }
        val action = "$USB_PERMISSION_ACTION.${context.packageName}.${device.deviceId}"
        val settled = AtomicBoolean(false)
        fun finish(error: String?) {
            if (settled.compareAndSet(false, true)) done(error)
        }
        val receiver = object : BroadcastReceiver() {
            override fun onReceive(receiverContext: Context?, intent: Intent?) {
                if (intent?.action != action) return
                runCatching { context.unregisterReceiver(this) }
                val granted = intent.getBooleanExtra(UsbManager.EXTRA_PERMISSION_GRANTED, false)
                finish(if (granted) null else "Izin USB ditolak.")
            }
        }
        ContextCompat.registerReceiver(
            context,
            receiver,
            IntentFilter(action),
            ContextCompat.RECEIVER_NOT_EXPORTED,
        )
        val intent = Intent(action).setPackage(context.packageName)
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) PendingIntent.FLAG_MUTABLE else 0
        val pending = PendingIntent.getBroadcast(context, device.deviceId, intent, flags)
        runCatching { manager.requestPermission(device, pending) }
            .onFailure {
                runCatching { context.unregisterReceiver(receiver) }
                finish("Permintaan izin USB gagal.")
            }
    }

    fun write(deviceId: Int?, vendorId: Int?, productId: Int?, bytes: ByteArray) {
        val device = find(deviceId, vendorId, productId)
            ?: error("Printer USB tidak ditemukan.")
        check(manager.hasPermission(device)) { "Izin USB diperlukan." }
        val iface = printerInterface(device)
            ?: error("Printer USB tidak memiliki endpoint tulis.")
        val endpoint = bulkOut(iface)
            ?: error("Printer USB tidak memiliki endpoint tulis.")
        val connection = manager.openDevice(device)
            ?: error("Printer USB tidak dapat dibuka.")
        try {
            check(connection.claimInterface(iface, true)) {
                "Printer USB sedang dipakai aplikasi lain."
            }
            for (offset in bytes.indices step USB_CHUNK_SIZE) {
                val size = minOf(USB_CHUNK_SIZE, bytes.size - offset)
                val sent = connection.bulkTransfer(
                    endpoint,
                    bytes,
                    offset,
                    size,
                    USB_TIMEOUT_MS,
                )
                if (sent != size) error("Gagal mengirim data ke printer USB.")
                if (offset + size < bytes.size) Thread.sleep(40)
            }
            val lines = bytes.count { it == '\n'.code.toByte() } + 1
            Thread.sleep((lines * 70L).coerceIn(1_200, 12_000))
        } finally {
            runCatching { connection.releaseInterface(iface) }
            runCatching { connection.close() }
        }
    }
}
