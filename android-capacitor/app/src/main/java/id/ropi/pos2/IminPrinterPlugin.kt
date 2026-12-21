package id.ropi.pos2

import android.content.Context
import android.os.Build
import android.util.Base64
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import com.imin.printer.INeoPrinterCallback
import com.imin.printer.InitPrinterCallback
import com.imin.printer.PrinterHelper
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

@CapacitorPlugin(name = "IminPrinter")
class IminPrinterPlugin : Plugin() {
    @PluginMethod
    fun probe(call: PluginCall) = run(call) {
        outcome(true, "ready")
            .put("model", Build.MODEL)
            .put("androidVersion", Build.VERSION.RELEASE)
            .apply {
                when (sdk()) {
                    IminSdk.V1 -> put("sdkVersion", legacyPrinter().version)
                    IminSdk.V2 -> {
                        val printer = readyV2(context.applicationContext)
                        put("sdkVersion", PrinterHelper.getSDKVersionName())
                        put("serviceVersion", printer.serviceVersion)
                    }
                }
            }
    }

    @PluginMethod
    fun submit(call: PluginCall) = run(call) {
        val width = call.getInt("width")
        require(width == 58 || width == 80) { "Lebar kertas printer iMin harus 58 mm atau 80 mm." }
        val encoded = call.getString("data").orEmpty()
        require(encoded.length in 1..699052) { "Ukuran data cetak iMin tidak valid." }
        val bytes = Base64.decode(encoded, Base64.NO_WRAP)
        require(
            bytes.size in 1..524288 && bytes.size >= 3 &&
                bytes[0] == 27.toByte() && bytes[1] == 64.toByte(),
        ) { "Format data cetak iMin tidak valid." }
        when (sdk()) {
            IminSdk.V1 -> {
                val printer = legacyPrinter()
                try {
                    printer.submit(bytes)
                } catch (_: Exception) {
                } catch (_: LinkageError) {
                }
                unknown()
            }
            IminSdk.V2 -> submitV2(readyV2(context.applicationContext), bytes)
        }
    }

    private fun legacyPrinter() = IminLegacyPrinter(context.applicationContext).also { it.checkReady() }

    private fun sdk() = selectIminSdk(Build.MANUFACTURER, Build.MODEL, Build.VERSION.SDK_INT)
        ?: error("Printer iMin bawaan belum didukung pada perangkat ini.")

    private fun submitV2(printer: PrinterHelper, bytes: ByteArray): JSObject {
        val completed = CountDownLatch(1)
        val callbackCode = AtomicReference<Int>()
        return try {
            printer.sendRAWData(bytes, object : INeoPrinterCallback() {
                override fun onRunResult(result: Boolean) {
                    if (!result) completed.countDown()
                }
                override fun onReturnString(value: String?) = Unit
                override fun onRaiseException(code: Int, message: String?) = completed.countDown()
                override fun onPrintResult(code: Int, message: String?) {
                    callbackCode.set(code)
                    completed.countDown()
                }
            })
            if (completed.await(8, TimeUnit.SECONDS) && callbackCode.get() == 1) {
                outcome(true, "confirmed_success")
            } else {
                unknown()
            }
        } catch (_: Exception) {
            unknown()
        } catch (_: LinkageError) {
            unknown()
        }
    }

    private fun run(call: PluginCall, action: () -> JSObject) {
        executor.execute {
            val response = try {
                action()
            } catch (e: Exception) {
                outcome(false, "failed_before_submission", e.message ?: "Printer iMin tidak siap.")
            } catch (_: LinkageError) {
                outcome(false, "failed_before_submission", "SDK iMin tidak tersedia.")
            }
            call.resolve(response)
        }
    }

    companion object {
        private val executor = Executors.newSingleThreadExecutor()
        private val bindLock = Any()
        private var connection: CountDownLatch? = null
        @Volatile private var connected = false

        private fun readyV2(context: Context): PrinterHelper {
            val printer = PrinterHelper.getInstance()
            if (!connected) {
                val pending = synchronized(bindLock) {
                    connection ?: CountDownLatch(1).also { latch ->
                        val started = try {
                            printer.initPrinterService(context, object : InitPrinterCallback {
                                override fun onConnected() {
                                    connected = true
                                    latch.countDown()
                                }
                                override fun onDisconnected() {
                                    connected = false
                                    synchronized(bindLock) {
                                        if (connection === latch) connection = null
                                    }
                                }
                            })
                        } catch (error: Exception) {
                            connection = null
                            throw error
                        } catch (error: LinkageError) {
                            connection = null
                            throw error
                        }
                        if (!started) {
                            connection = null
                            error("Layanan printer iMin tidak tersedia.")
                        }
                        connection = latch
                    }
                }
                pending.await(3, TimeUnit.SECONDS)
                if (!connected) {
                    synchronized(bindLock) {
                        if (connection === pending) connection = null
                    }
                    error("Layanan printer iMin belum terhubung.")
                }
            }
            val code = printer.printerStatus
            check(code == 0) { "Printer iMin belum siap (kode $code). Periksa printer dan kertas." }
            check(printer.serviceVersion == "2.0.10_2408151031") {
                "Versi layanan printer iMin pada unit ini belum diverifikasi."
            }
            return printer
        }

        private fun outcome(ok: Boolean, state: String, error: String? = null) =
            JSObject().put("ok", ok).put("outcome", state).apply {
                if (error != null) {
                    put(
                        "error",
                        JSObject().put("message", error)
                            .put("postPrint", state == "unknown_outcome"),
                    )
                }
            }

        private fun unknown() = outcome(
            false,
            "unknown_outcome",
            "Hasil cetak iMin belum diketahui. Periksa struk sebelum mencetak ulang.",
        )
    }
}
