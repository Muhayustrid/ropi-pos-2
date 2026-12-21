package id.ropi.pos2

import android.Manifest
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.security.MessageDigest
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

private const val MAX_METADATA_BYTES = 64L * 1024
private const val PROVIDER_AUTHORITY_SUFFIX = ".apkupdates"
private const val STAGING_DIR = "apk_update"

@CapacitorPlugin(name = "ApkUpdater")
class ApkUpdaterPlugin : Plugin() {
    private val executor = Executors.newSingleThreadExecutor()
    private val busy = AtomicBoolean(false)
    @Volatile private var verified: Verified? = null

    private data class Verified(val metadata: UpdateMetadata, val origin: String, val identity: String)

    private val transport: FrappeConnectionPlugin?
        get() = bridge.getPlugin("FrappeConnection")?.instance as? FrappeConnectionPlugin

    @PluginMethod
    fun getInfo(call: PluginCall) {
        val info = runCatching { packageInfo(0) }.getOrNull()
        if (info == null) {
            call.reject("Versi aplikasi tidak terbaca.")
            return
        }
        call.resolve(
            JSObject()
                .put("versionName", info.versionName)
                .put("versionCode", versionCode(info))
                .put("canInstall", canInstall()),
        )
    }

    @PluginMethod
    fun check(call: PluginCall) {
        executor.execute {
            try {
                val connection = transport ?: error("Transport sesi tidak tersedia.")
                invalidateIfChanged(connection)
                val installed = packageInfo(0)
                val installedCode = versionCode(installed)
                val origin = savedOrigin(context).orEmpty()
                val identity = connection.updateIdentity()
                val body = ByteArrayOutputStream()
                connection.updateGet(updateCheckPath(installedCode), MAX_METADATA_BYTES) { input ->
                    val buffer = ByteArray(2048)
                    while (true) {
                        val read = input.read(buffer)
                        if (read < 0) break
                        require(body.size() + read <= MAX_METADATA_BYTES) { "Metadata pembaruan terlalu besar." }
                        body.write(buffer, 0, read)
                    }
                }
                require(origin == savedOrigin(context).orEmpty() && identity == connection.updateIdentity()) {
                    "Sesi atau server berubah. Periksa pembaruan lagi."
                }
                val checkResult = parseApkCheck(body.toString(Charsets.UTF_8.name()))
                val response = JSObject()
                    .put("installedVersionName", installed.versionName)
                    .put("installedVersionCode", installedCode)
                val offer = checkResult.release?.takeIf { isNewer(it, installedCode) }
                if (offer == null) {
                    verified = null
                    clearStaged()
                    response.put("update", JSONObject.NULL)
                } else {
                    verified = Verified(offer, origin, identity)
                    clearStaged()
                    response.put(
                        "update",
                        JSObject()
                            .put("versionName", offer.versionName)
                            .put("versionCode", offer.versionCode)
                            .put("sizeBytes", offer.sizeBytes)
                            .put("notes", offer.notes),
                    )
                }
                call.resolve(response)
            } catch (error: Exception) {
                verified = null
                clearStaged()
                call.reject(error.localizedMessage ?: "Tidak dapat memeriksa pembaruan.")
            }
        }
    }

    private fun canInstall() = Build.VERSION.SDK_INT < 26 || context.packageManager.canRequestPackageInstalls()

    @PluginMethod
    fun downloadAndInstall(call: PluginCall) {
        val current = verified
        if (current == null) {
            call.reject("Periksa pembaruan terlebih dahulu.")
            return
        }
        if (!canInstall()) {
            call.resolve(JSObject().put("status", "permission-required"))
            return
        }
        if (!busy.compareAndSet(false, true)) {
            call.reject("Unduhan pembaruan sedang berjalan.")
            return
        }
        executor.execute {
            var failureCode = "UPDATE_DOWNLOAD_FAILED"
            try {
                val connection = transport ?: error("Transport sesi tidak tersedia.")
                requireSameConnection(connection, current)
                val installed = packageInfo(0)
                if (!isNewer(current.metadata, versionCode(installed))) {
                    verified = null
                    clearStaged()
                    error("Tidak ada versi yang lebih baru.")
                }
                val file = stagedFile(current.metadata.versionCode)
                download(connection, current.metadata, file)
                failureCode = "UPDATE_VERIFICATION_FAILED"
                try {
                    verifyArchive(file, current.metadata)
                } catch (error: Exception) {
                    file.delete()
                    throw error
                }
                requireSameConnection(connection, current)
                failureCode = "UPDATE_INSTALLER_FAILED"
                launchInstaller(file)
                call.resolve(JSObject().put("status", "installer-opened"))
            } catch (error: Exception) {
                call.reject(
                    error.localizedMessage ?: "Pembaruan gagal dipasang.",
                    if (error is SignerMismatch) "UPDATE_SIGNER_MISMATCH" else failureCode,
                )
            } finally {
                busy.set(false)
            }
        }
    }

    @PluginMethod
    fun openInstallPermissionSettings(call: PluginCall) {
        if (Build.VERSION.SDK_INT < 26) {
            call.resolve()
            return
        }
        val intent = Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + context.packageName))
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (runCatching { context.startActivity(intent) }.isFailure) {
            call.reject("Pengaturan izin instalasi tidak tersedia.")
            return
        }
        call.resolve()
    }

    override fun handleOnDestroy() {
        executor.shutdownNow()
        super.handleOnDestroy()
    }

    private fun invalidateIfChanged(connection: FrappeConnectionPlugin) {
        val current = verified ?: return
        if (current.origin != savedOrigin(context).orEmpty() || current.identity != connection.updateIdentity()) {
            verified = null
            clearStaged()
        }
    }

    private fun requireSameConnection(connection: FrappeConnectionPlugin, current: Verified) {
        if (current.origin != savedOrigin(context).orEmpty() || current.identity != connection.updateIdentity()) {
            verified = null
            clearStaged()
            error("Sesi atau server berubah. Periksa pembaruan lagi.")
        }
    }

    private fun download(connection: FrappeConnectionPlugin, metadata: UpdateMetadata, target: File) {
        val temp = File(target.parentFile, target.name + ".tmp")
        temp.delete()
        try {
            val output = FileOutputStream(temp)
            try {
                connection.updateGet(updateDownloadPath(metadata.versionCode), metadata.sizeBytes) { input ->
                    copyVerified(input, output, metadata.sizeBytes, metadata.sha256)
                }
                output.fd.sync()
            } finally {
                output.close()
            }
            require(temp.renameTo(target)) { "Tidak dapat menyimpan berkas pembaruan." }
        } catch (error: Exception) {
            temp.delete()
            target.delete()
            throw error
        }
    }

    private class SignerMismatch : IllegalArgumentException("Tanda tangan APK tidak cocok dengan aplikasi terpasang.")

    private fun verifyArchive(file: File, metadata: UpdateMetadata) {
        require(file.length() == metadata.sizeBytes) { "Ukuran berkas pembaruan tidak cocok." }
        val archive = packageArchiveInfo(file) ?: error("Berkas pembaruan bukan APK yang valid.")
        require(archive.packageName == context.packageName) { "APK berasal dari aplikasi lain." }
        require(versionCode(archive) == metadata.versionCode) { "Versi APK tidak cocok dengan metadata." }
        val archiveSigners = signerDigests(archive)
        require(archiveSigners.isNotEmpty()) { "APK pembaruan tidak ditandatangani." }
        if (!signersMatch(signerDigests(packageInfo(signatureFlags())), archiveSigners)) throw SignerMismatch()
    }

    private fun launchInstaller(file: File) {
        val uri = FileProvider.getUriForFile(context, context.packageName + PROVIDER_AUTHORITY_SUFFIX, file)
        val base = Intent(Intent.ACTION_VIEW)
            .setDataAndType(uri, "application/vnd.android.package-archive")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        val installer = trustedInstallerPackage(
            context.packageManager.queryIntentActivities(base, 0)
                .mapNotNull { it.activityInfo?.packageName }
                .distinct(),
        ) { pkg ->
            context.packageManager.checkPermission(Manifest.permission.INSTALL_PACKAGES, pkg) ==
                PackageManager.PERMISSION_GRANTED
        } ?: error("Aplikasi penginstal sistem tidak ditemukan.")
        context.startActivity(base.setPackage(installer))
    }

    private fun packageInfo(flags: Int): PackageInfo =
        context.packageManager.getPackageInfo(context.packageName, flags)

    private fun signatureFlags() =
        if (Build.VERSION.SDK_INT >= 28) PackageManager.GET_SIGNING_CERTIFICATES else PackageManager.GET_SIGNATURES

    @Suppress("DEPRECATION")
    private fun packageArchiveInfo(file: File): PackageInfo? =
        context.packageManager.getPackageArchiveInfo(file.absolutePath, signatureFlags())

    @Suppress("DEPRECATION")
    private fun signerDigests(info: PackageInfo): Set<String> {
        val certificates = if (Build.VERSION.SDK_INT >= 28) {
            info.signingInfo?.apkContentsSigners ?: return emptySet()
        } else {
            info.signatures ?: return emptySet()
        }
        return certificates.mapTo(mutableSetOf()) { certificate ->
            MessageDigest.getInstance("SHA-256").digest(certificate.toByteArray()).joinToString("") { "%02x".format(it) }
        }
    }

    private fun versionCode(info: PackageInfo): Long =
        if (Build.VERSION.SDK_INT >= 28) info.longVersionCode
        else @Suppress("DEPRECATION") info.versionCode.toLong()

    private fun stagingDir(): File = File(context.filesDir, STAGING_DIR).apply { mkdirs() }

    private fun stagedFile(versionCode: Long) = File(stagingDir(), "update-$versionCode.apk")

    private fun clearStaged() {
        stagingDir().listFiles()?.forEach { it.deleteRecursively() }
    }
}
