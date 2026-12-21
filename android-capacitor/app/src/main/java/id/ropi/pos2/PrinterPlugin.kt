package id.ropi.pos2

import android.Manifest
import android.os.Build
import android.util.Base64
import com.getcapacitor.JSArray
import com.getcapacitor.JSObject
import com.getcapacitor.PermissionState
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import com.getcapacitor.annotation.Permission
import com.getcapacitor.annotation.PermissionCallback
import org.json.JSONObject
import java.util.concurrent.Executors

@CapacitorPlugin(
    name = "Printer",
    permissions = [
        Permission(
            alias = "bluetooth",
            strings = [Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.BLUETOOTH_SCAN],
        ),
    ],
)
class PrinterPlugin : Plugin() {
    private val executor = Executors.newSingleThreadExecutor()
    private val printer by lazy { PrinterBridge(context) }
    private val usb by lazy { UsbPrinterBridge(context) }

    private fun granted() = Build.VERSION.SDK_INT < 31 || getPermissionState("bluetooth") == PermissionState.GRANTED
    private fun result(message: String? = null) =
        JSObject().put("ok", message == null).put("error", message?.let { JSObject().put("message", it) } ?: JSONObject.NULL)
    private fun reply(call: PluginCall, value: JSObject) { activity.runOnUiThread { call.resolve(value) } }

    private fun job(call: PluginCall, work: () -> JSObject) {
        try {
            executor.execute {
                val value = try {
                    check(granted()) { "Izin Bluetooth ditolak." }
                    work()
                } catch (_: SecurityException) {
                    result("Izin Bluetooth ditolak.")
                } catch (e: Exception) {
                    result(e.message ?: "Operasi printer gagal.")
                }
                reply(call, value)
            }
        } catch (_: java.util.concurrent.RejectedExecutionException) {
            reply(call, result("Layanan printer telah ditutup."))
        }
    }

    private fun usbJob(call: PluginCall, work: () -> JSObject) {
        try {
            executor.execute {
                val value = try {
                    work()
                } catch (_: SecurityException) {
                    result("Izin USB ditolak.")
                } catch (e: Exception) {
                    result(e.message ?: "Operasi printer USB gagal.")
                }
                reply(call, value)
            }
        } catch (_: java.util.concurrent.RejectedExecutionException) {
            reply(call, result("Layanan printer telah ditutup."))
        }
    }

    private fun address(call: PluginCall) =
        call.getString("address")?.takeIf { it.matches(Regex("(?i)([0-9a-f]{2}:){5}[0-9a-f]{2}")) }
            ?: error("Alamat printer Bluetooth tidak valid.")

    private fun decoded(call: PluginCall): ByteArray {
        val encoded = call.getString("data") ?: ""
        require(encoded.isNotEmpty() && encoded.length <= 699052) { "Ukuran data cetak tidak valid." }
        val bytes = try {
            Base64.decode(encoded, Base64.NO_WRAP)
        } catch (_: IllegalArgumentException) {
            error("Data cetak bukan Base64 yang valid.")
        }
        require(bytes.size in 1..524288) { "Ukuran data cetak tidak valid." }
        return bytes
    }

    @PluginMethod fun hasPermission(call: PluginCall) = reply(call, result().put("granted", granted()))

    @PluginMethod fun requestPermission(call: PluginCall) {
        if (granted()) permissionResult(call)
        else requestPermissionForAlias("bluetooth", call, "permissionResult")
    }

    @PermissionCallback fun permissionResult(call: PluginCall) {
        val allowed = granted()
        reply(call, result(if (allowed) null else "Izin Bluetooth ditolak.").put("granted", allowed))
    }

    @PluginMethod fun listDevices(call: PluginCall) = job(call) {
        val devices = JSArray()
        printer.paired().sortedBy { it.name ?: it.address }.forEach {
            devices.put(JSObject().put("name", it.name ?: it.address).put("address", it.address))
        }
        result().put("devices", devices)
    }

    @PluginMethod fun connect(call: PluginCall) = job(call) { printer.send(address(call), null); result() }

    @PluginMethod fun write(call: PluginCall) = job(call) {
        printer.send(address(call), decoded(call))
        result()
    }

    @PluginMethod fun listUsbDevices(call: PluginCall) = usbJob(call) {
        val devices = JSArray()
        usb.list().forEach { row ->
            devices.put(
                JSObject()
                    .put("name", row["name"])
                    .put("manufacturer", row["manufacturer"])
                    .put("vendorId", row["vendorId"])
                    .put("productId", row["productId"])
                    .put("deviceId", row["deviceId"])
                    .put("hasPermission", row["hasPermission"]),
            )
        }
        result().put("devices", devices)
    }

    @PluginMethod fun requestUsbPermission(call: PluginCall) {
        val deviceId = call.getInt("deviceId")
        val vendorId = call.getInt("vendorId")
        val productId = call.getInt("productId")
        if (deviceId == null && (vendorId == null || productId == null)) {
            reply(call, result("Perangkat USB tidak valid."))
            return
        }
        usb.requestPermission(deviceId, vendorId, productId) { error -> reply(call, result(error)) }
    }

    @PluginMethod fun writeUsb(call: PluginCall) = usbJob(call) {
        val deviceId = call.getInt("deviceId")
        val vendorId = call.getInt("vendorId")
        val productId = call.getInt("productId")
        usb.write(deviceId, vendorId, productId, decoded(call))
        result()
    }

    @PluginMethod fun disconnect(call: PluginCall) { printer.disconnect(); reply(call, result()) }

    @PluginMethod fun openCashDrawer(call: PluginCall) = job(call) {
        val pin = call.getInt("pin", 2) ?: 2
        require(pin == 2 || pin == 5) { "Pin laci harus 2 atau 5." }
        printer.send(address(call), drawerBytes(pin))
        result()
    }

    override fun handleOnDestroy() {
        printer.close()
        executor.shutdownNow()
        super.handleOnDestroy()
    }
}
