package id.ropi.pos2

import android.content.pm.PackageInfo
import android.os.Build
import com.getcapacitor.Bridge
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

private const val MAX_OTA_MANIFEST_BYTES = 32L * 1024

@CapacitorPlugin(name = "WebBundleUpdater")
class WebBundleUpdaterPlugin : Plugin() {
    private val executor = Executors.newSingleThreadExecutor()
    private val busy = AtomicBoolean(false)
    private var restarting = false

    private val transport: FrappeConnectionPlugin?
        get() = bridge.getPlugin("FrappeConnection")?.instance as? FrappeConnectionPlugin

    private fun store(): WebBundleStore = WebBundleStore.forContext(context)

    @PluginMethod
    fun getStatus(call: PluginCall) {
        val st = store()
        val installedCode = installedVersionCode()
        val runningBase = runCatching { bridge.serverBasePath }.getOrNull()
        val isUsingOta = runningBase != null && runningBase != Bridge.DEFAULT_WEB_ASSET_DIR
        val runningHash = st.effectiveContentHash(runningBase, readBuiltInContentHash())
        call.resolve(
            JSObject()
                .put("installedVersionCode", installedCode)
                .put("activeBundleId", st.activeBundleId())
                .put("pendingBundleId", st.pendingBundleId())
                .put("runningHash", runningHash)
                .put("isUsingOta", isUsingOta),
        )
    }

    @PluginMethod
    fun markReady(call: PluginCall) {
        call.resolve(JSObject().put("ready", true).put("activeBundleId", store().activeBundleId()))
    }

    @PluginMethod
    fun checkAndStage(call: PluginCall) {
        if (!busy.compareAndSet(false, true)) {
            call.resolve(JSObject().put("status", "busy"))
            return
        }
        executor.execute {
            try {
                val connection = transport ?: error("Transport sesi tidak tersedia.")
                val installedCode = installedVersionCode()
                val origin = savedOrigin(context).orEmpty()
                val identity = connection.updateIdentity()

                val body = ByteArrayOutputStream()
                connection.updateGet(otaPath(), MAX_OTA_MANIFEST_BYTES) { input ->
                    val buffer = ByteArray(2048)
                    while (true) {
                        val read = input.read(buffer)
                        if (read < 0) break
                        require(body.size() + read <= MAX_OTA_MANIFEST_BYTES) {
                            "Metadata OTA terlalu besar."
                        }
                        body.write(buffer, 0, read)
                    }
                }
                require(origin == savedOrigin(context).orEmpty() && identity == connection.updateIdentity()) {
                    "Sesi atau server berubah."
                }

                val manifest = parseOtaLatest(body.toString(Charsets.UTF_8.name()))
                if (manifest == null) {
                    call.resolve(JSObject().put("status", "none"))
                    return@execute
                }
                if (installedCode < manifest.minApkVersionCode) {
                    call.resolve(
                        JSObject()
                            .put("status", "native-upgrade-required")
                            .put("minNativeVersionCode", manifest.minApkVersionCode),
                    )
                    return@execute
                }

                val st = store()
                if (st.failedBundleId() == manifest.bundleId) {
                    call.resolve(JSObject().put("status", "skipped-failed"))
                    return@execute
                }

                val runningBase = runCatching { bridge.serverBasePath }.getOrNull()
                val runningHash = st.effectiveContentHash(runningBase, readBuiltInContentHash())
                if (runningHash == manifest.contentHash) {
                    call.resolve(
                        JSObject()
                            .put("status", "up-to-date")
                            .put("bundleId", manifest.bundleId)
                            .put("contentHash", manifest.contentHash),
                    )
                    return@execute
                }

                val targetDir = st.bundleDir(manifest.bundleId)
                if (st.pendingBundleId() == manifest.bundleId && st.isValidBundleDir(targetDir)) {
                    call.resolve(
                        JSObject()
                            .put("status", "ready")
                            .put("bundleId", manifest.bundleId)
                            .put("versionName", manifest.versionName)
                            .put("sizeBytes", manifest.sizeBytes),
                    )
                    return@execute
                }

                val root = st.bundlesRoot()
                val tmpZip = File(root, "${manifest.bundleId}.zip.tmp")
                val tmpExtract = File(root, "${manifest.bundleId}.extract.tmp")
                tmpZip.delete()
                tmpExtract.deleteRecursively()

                try {
                    FileOutputStream(tmpZip).use { output ->
                        connection.updateGet(otaPath(manifest.bundleId), manifest.sizeBytes) { input ->
                            copyVerified(input, output, manifest.sizeBytes, manifest.sha256, MAX_OTA_ZIP_BYTES)
                        }
                        output.fd.sync()
                    }
                    require(origin == savedOrigin(context).orEmpty() && identity == connection.updateIdentity()) {
                        "Sesi atau server berubah."
                    }

                    extractZipSafely(tmpZip, tmpExtract)
                    val metaFile = File(tmpExtract, "ota-version.json")
                    val extractedHash = if (metaFile.isFile) {
                        parseOtaContentHash(metaFile.readText(Charsets.UTF_8))
                    } else null
                    require(extractedHash == manifest.contentHash) {
                        "Hash konten bundel OTA tidak cocok."
                    }
                    require(st.isValidBundleDir(tmpExtract)) { "Aset awal bundel OTA tidak lengkap." }

                    if (targetDir.exists()) targetDir.deleteRecursively()
                    require(tmpExtract.renameTo(targetDir)) {
                        "Tidak dapat menyimpan bundel OTA."
                    }
                    st.stagePending(installedCode, manifest.bundleId, manifest.contentHash)
                    st.pruneUnused()
                } finally {
                    tmpZip.delete()
                    if (tmpExtract.exists()) tmpExtract.deleteRecursively()
                }

                call.resolve(
                    JSObject()
                        .put("status", "ready")
                        .put("bundleId", manifest.bundleId)
                        .put("versionName", manifest.versionName)
                        .put("sizeBytes", manifest.sizeBytes),
                )
            } catch (error: Exception) {
                call.reject(error.localizedMessage ?: "Gagal memeriksa pembaruan tampilan.")
            } finally {
                busy.set(false)
            }
        }
    }

    @PluginMethod
    fun applyNow(call: PluginCall) {
        val dir = store().pendingBootDirectory()
        if (dir == null) {
            call.reject("Tidak ada pembaruan tampilan yang siap diterapkan.")
            return
        }
        bridge.executeOnMainThread {
            if (restarting || !store().authorizePendingBoot(dir.name)) {
                call.reject("Pembaruan tampilan sudah berubah atau sedang diterapkan.")
                return@executeOnMainThread
            }
            restarting = true
            call.resolve(JSObject().put("applied", true))
            activity.recreate()
        }
    }

    @PluginMethod
    fun resetToBuiltIn(call: PluginCall) {
        store().resetToBuiltIn(installedVersionCode())
        bridge.executeOnMainThread {
            bridge.setServerAssetPath(Bridge.DEFAULT_WEB_ASSET_DIR)
            call.resolve(JSObject().put("reset", true))
        }
    }

    override fun handleOnDestroy() {
        executor.shutdownNow()
        super.handleOnDestroy()
    }

    private fun readBuiltInContentHash(): String? = runCatching {
        context.assets.open("public/ota-version.json").bufferedReader(Charsets.UTF_8).use {
            parseOtaContentHash(it.readText())
        }
    }.getOrNull()

    private fun installedVersionCode(): Long {
        val info: PackageInfo = context.packageManager.getPackageInfo(context.packageName, 0)
        return if (Build.VERSION.SDK_INT >= 28) info.longVersionCode
        else @Suppress("DEPRECATION") info.versionCode.toLong()
    }
}
