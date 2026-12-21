package id.ropi.pos2

import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothSocket
import android.content.Context
import java.io.IOException
import java.util.UUID

internal val SPP_UUID: UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")
internal fun drawerBytes(pin: Int) = byteArrayOf(27, 112, if (pin == 5) 1 else 0, 25, -6)
internal fun writePaced(bytes: ByteArray, write: (Int, Int) -> Unit, wait: (Long) -> Unit) {
    for (offset in bytes.indices step 2000) {
        write(offset, minOf(2000, bytes.size - offset))
        if (offset + 2000 < bytes.size) wait(40)
    }
    wait(((bytes.count { it == 10.toByte() } + 1) * 70L).coerceIn(1200, 12000))
}

internal class PrinterBridge(private val context: Context) {
    private var active: BluetoothSocket? = null
    private var closed = false
    private fun adapter() = (context.getSystemService(BluetoothManager::class.java)?.adapter
        ?: error("Perangkat ini tidak memiliki Bluetooth.")).also {
        check(it.isEnabled) { "Bluetooth mati. Aktifkan Bluetooth Android." }
    }
    fun paired() = adapter().bondedDevices
    fun send(address: String, bytes: ByteArray?) {
        val bluetooth = adapter()
        val device = bluetooth.bondedDevices.firstOrNull { it.address.equals(address, ignoreCase = true) }
            ?: error("Printer belum dipasangkan di Android.")
        val socket = try {
            device.createRfcommSocketToServiceRecord(SPP_UUID)
        } catch (e: IOException) {
            throw IOException("Gagal membuka koneksi printer Bluetooth.", e)
        }
        try {
            synchronized(this) {
                check(!closed) { "Layanan printer telah ditutup." }
                active = socket
            }
            try {
                bluetooth.cancelDiscovery()
                socket.connect()
            } catch (e: IOException) {
                throw IOException("Gagal menghubungkan printer Bluetooth.", e)
            }
            if (bytes != null) try {
                val out = socket.outputStream
                writePaced(bytes, { offset, size -> out.write(bytes, offset, size); out.flush() }, Thread::sleep)
            } catch (e: IOException) {
                throw IOException("Gagal mengirim data. Periksa hasil cetak sebelum mencoba ulang.", e)
            }
        } finally {
            runCatching { socket.close() }
            synchronized(this) { if (active === socket) active = null }
        }
    }
    @Synchronized fun disconnect() { runCatching { active?.close() } }
    @Synchronized fun close() { closed = true; disconnect() }
}
