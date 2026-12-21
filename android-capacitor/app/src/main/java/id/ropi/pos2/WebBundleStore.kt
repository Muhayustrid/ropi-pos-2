package id.ropi.pos2

import android.content.Context
import android.content.SharedPreferences
import java.io.File

private const val OTA_PREFS_NAME = "ropi_pos2_ota_bundle"
private const val OTA_BUNDLES_DIR = "ota_bundles"
private const val KEY_APK_VERSION_CODE = "apk_version_code"
private const val KEY_ACTIVE_BUNDLE_ID = "active_bundle_id"
private const val KEY_ACTIVE_CONTENT_HASH = "active_content_hash"
private const val KEY_PENDING_BUNDLE_ID = "pending_bundle_id"
private const val KEY_PENDING_CONTENT_HASH = "pending_content_hash"
private const val KEY_PENDING_BOOT_ATTEMPTS = "pending_boot_attempts"
private const val KEY_AUTHORIZED_BUNDLE_ID = "authorized_bundle_id"
private const val KEY_FAILED_BUNDLE_ID = "failed_bundle_id"
private const val MAX_PENDING_BOOT_ATTEMPTS = 2
private val ENTRY_SCRIPT = Regex("""<script\b[^>]*\bsrc="(/assets/[\w.-]+\.js)"[^>]*>""")
private val ENTRY_ASSET = Regex("""\b(?:src|href)="(/assets/[\w.-]+)"""")

internal interface OtaKeyValue {
    fun getString(key: String): String?
    fun getLong(key: String, default: Long): Long
    fun getInt(key: String, default: Int): Int
    fun putString(key: String, value: String?)
    fun putLong(key: String, value: Long)
    fun putInt(key: String, value: Int)
    fun clear()
}

private class SharedPrefsKeyValue(private val prefs: SharedPreferences) : OtaKeyValue {
    override fun getString(key: String): String? = prefs.getString(key, null)
    override fun getLong(key: String, default: Long): Long = prefs.getLong(key, default)
    override fun getInt(key: String, default: Int): Int = prefs.getInt(key, default)
    override fun putString(key: String, value: String?) {
        prefs.edit().apply { if (value == null) remove(key) else putString(key, value) }.commit()
    }
    override fun putLong(key: String, value: Long) {
        prefs.edit().putLong(key, value).commit()
    }
    override fun putInt(key: String, value: Int) {
        prefs.edit().putInt(key, value).commit()
    }
    override fun clear() {
        prefs.edit().clear().commit()
    }
}

/**
 * Manages local OTA web bundle lifecycle with automatic rollback on boot crash
 * and automatic reset when a newer native APK is installed.
 */
internal class WebBundleStore(
    private val rootDir: File,
    private val kv: OtaKeyValue,
) {
    companion object {
        fun forContext(context: Context): WebBundleStore = WebBundleStore(
            File(context.filesDir, OTA_BUNDLES_DIR),
            SharedPrefsKeyValue(context.getSharedPreferences(OTA_PREFS_NAME, Context.MODE_PRIVATE)),
        )
    }

    fun bundlesRoot(): File = rootDir.apply { mkdirs() }

    fun bundleDir(bundleId: String): File {
        require(OTA_BUNDLE_ID.matches(bundleId)) { "ID bundel OTA tidak valid." }
        return File(bundlesRoot(), bundleId)
    }

    fun isValidBundleDir(dir: File): Boolean {
        val html = runCatching { File(dir, "index.html").readText() }.getOrNull() ?: return false
        return ENTRY_SCRIPT.containsMatchIn(html) && ENTRY_ASSET.findAll(html).all { match ->
            val asset = File(dir, match.groupValues[1].removePrefix("/"))
            asset.isFile && asset.length() > 0L
        }
    }

    fun activeBundleId(): String? = kv.getString(KEY_ACTIVE_BUNDLE_ID)
    fun activeContentHash(): String? = kv.getString(KEY_ACTIVE_CONTENT_HASH)
    fun pendingBundleId(): String? = kv.getString(KEY_PENDING_BUNDLE_ID)
    fun pendingContentHash(): String? = kv.getString(KEY_PENDING_CONTENT_HASH)
    fun failedBundleId(): String? = kv.getString(KEY_FAILED_BUNDLE_ID)

    fun resolveBootDirectory(installedApkVersionCode: Long): File? {
        val savedCode = kv.getLong(KEY_APK_VERSION_CODE, -1L)
        if (savedCode != installedApkVersionCode) {
            resetToBuiltIn(installedApkVersionCode)
            return null
        }

        val pending = pendingBundleId()
        if (pending != null && pending == kv.getString(KEY_AUTHORIZED_BUNDLE_ID)) {
            val attempts = kv.getInt(KEY_PENDING_BOOT_ATTEMPTS, 0)
            val dir = runCatching { bundleDir(pending) }.getOrNull()
            if (attempts >= MAX_PENDING_BOOT_ATTEMPTS || dir == null || !isValidBundleDir(dir)) {
                rejectBoot(pending)
            } else {
                kv.putInt(KEY_PENDING_BOOT_ATTEMPTS, attempts + 1)
                return dir
            }
        }

        val active = activeBundleId()
        if (active != null) {
            val dir = runCatching { bundleDir(active) }.getOrNull()
            if (dir != null && isValidBundleDir(dir)) return dir
            rejectBoot(active)
        }
        return null
    }

    fun stagePending(installedApkVersionCode: Long, bundleId: String, contentHash: String) {
        kv.putString(KEY_AUTHORIZED_BUNDLE_ID, null)
        kv.putLong(KEY_APK_VERSION_CODE, installedApkVersionCode)
        kv.putString(KEY_PENDING_BUNDLE_ID, bundleId)
        kv.putString(KEY_PENDING_CONTENT_HASH, contentHash)
        kv.putInt(KEY_PENDING_BOOT_ATTEMPTS, 0)
        if (kv.getString(KEY_FAILED_BUNDLE_ID) == bundleId) {
            kv.putString(KEY_FAILED_BUNDLE_ID, null)
        }
    }

    fun pendingBootDirectory(): File? {
        val pending = pendingBundleId() ?: return null
        val dir = runCatching { bundleDir(pending) }.getOrNull() ?: return null
        if (!isValidBundleDir(dir)) {
            rejectBoot(pending)
            return null
        }
        return dir
    }

    fun authorizePendingBoot(bundleId: String): Boolean {
        if (pendingBundleId() != bundleId) return false
        kv.putString(KEY_AUTHORIZED_BUNDLE_ID, bundleId)
        return true
    }

    fun markReady(runningDirectory: File): String? {
        val pending = pendingBundleId()
        if (pending != null) {
            val pendingHash = pendingContentHash()
            val dir = runCatching { bundleDir(pending) }.getOrNull()
            if (dir == runningDirectory && isValidBundleDir(dir)) {
                kv.putString(KEY_ACTIVE_BUNDLE_ID, pending)
                kv.putString(KEY_ACTIVE_CONTENT_HASH, pendingHash)
                clearPending()
            }
        }
        return activeBundleId()
    }

    fun rejectBoot(bundleId: String) {
        if (bundleId != pendingBundleId() && bundleId != activeBundleId()) return
        kv.putString(KEY_FAILED_BUNDLE_ID, bundleId)
        if (bundleId == pendingBundleId()) clearPending()
        if (bundleId == activeBundleId()) {
            kv.putString(KEY_ACTIVE_BUNDLE_ID, null)
            kv.putString(KEY_ACTIVE_CONTENT_HASH, null)
        }
        runCatching { bundleDir(bundleId).deleteRecursively() }
    }

    private fun clearPending() {
        kv.putString(KEY_AUTHORIZED_BUNDLE_ID, null)
        kv.putString(KEY_PENDING_BUNDLE_ID, null)
        kv.putString(KEY_PENDING_CONTENT_HASH, null)
        kv.putInt(KEY_PENDING_BOOT_ATTEMPTS, 0)
    }

    fun resetToBuiltIn(installedApkVersionCode: Long) {
        kv.clear()
        kv.putLong(KEY_APK_VERSION_CODE, installedApkVersionCode)
        if (rootDir.exists()) {
            rootDir.listFiles()?.forEach { it.deleteRecursively() }
        }
    }

    fun effectiveContentHash(runningBasePath: String?, builtInHash: String?): String? {
        val base = runningBasePath.orEmpty()
        val baseName = if (base.isNotEmpty()) File(base).name else ""
        val active = activeBundleId()
        val pending = pendingBundleId()
        if (pending != null && baseName == pending) return pendingContentHash() ?: readDirHash(bundleDir(pending))
        if (active != null && baseName == active) return activeContentHash() ?: readDirHash(bundleDir(active))
        return builtInHash
    }

    private fun readDirHash(dir: File): String? {
        val meta = File(dir, "ota-version.json")
        if (!meta.isFile) return null
        return runCatching { parseOtaContentHash(meta.readText(Charsets.UTF_8)) }.getOrNull()
    }

    fun pruneUnused() {
        val keep = setOfNotNull(activeBundleId(), pendingBundleId())
        rootDir.listFiles()?.forEach { entry ->
            if (entry.name !in keep) {
                entry.deleteRecursively()
            }
        }
    }
}
