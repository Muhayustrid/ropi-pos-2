package id.ropi.pos2

import android.content.Context
import com.imin.printerlib.IminPrintUtils

internal class IminLegacyPrinter(context: Context) {
    private val printer = IminPrintUtils.getInstance(context)
    private val usb = IminPrintUtils.PrintConnectType.USB

    fun checkReady() {
        printer.initPrinter(usb)
        val code = printer.getPrinterStatus(usb)
        check(code == 0) { "Printer iMin belum siap (kode $code). Periksa printer dan kertas." }
    }

    val version: String get() = IminPrintUtils.getSDKVersionName()

    fun submit(bytes: ByteArray) {
        printer.sendRAWData(bytes)
    }
}
