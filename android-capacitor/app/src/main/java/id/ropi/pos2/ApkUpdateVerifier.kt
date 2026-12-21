package id.ropi.pos2

import java.io.InputStream
import java.io.OutputStream
import java.security.MessageDigest

internal const val MAX_APK_BYTES = 32L * 1024 * 1024
internal const val MAX_OTA_ZIP_BYTES = 16L * 1024 * 1024
internal const val MAX_OTA_EXTRACTED_BYTES = 48L * 1024 * 1024
internal const val MAX_OTA_FILES = 1000

internal const val UPDATE_LATEST_PATH = "/api/method/ropi_pos_2.api.updates.check_apk_update"
private val UPDATE_CHECK_PATH =
    Regex("^/api/method/ropi_pos_2\\.api\\.updates\\.check_apk_update\\?current_version_code=[1-9][0-9]{0,9}$")
private val UPDATE_DOWNLOAD_PATH =
    Regex("^/api/method/ropi_pos_2\\.api\\.updates\\.download_apk\\?version_code=[1-9][0-9]{0,9}$")
internal const val OTA_LATEST_PATH = "/api/method/ropi_pos_2.api.updates.check_ota_update"
private val OTA_DOWNLOAD_PATH =
    Regex("^/api/method/ropi_pos_2\\.api\\.updates\\.download_ota_bundle\\?bundle_id=[0-9a-f]{16}$")

internal val OTA_BUNDLE_ID = Regex("^[0-9a-f]{16}$")
private val SHA256_HEX = Regex("^[0-9a-fA-F]{64}$")
private val CHECK_APK_FIELDS = setOf(
    "min_supported_apk_version_code",
    "force_update",
    "release",
)
private val RELEASE_FIELDS = setOf(
    "name",
    "version_name",
    "version_code",
    "size_bytes",
    "sha256",
    "min_ota_compatible",
    "release_notes",
    "published_at",
)
private val OTA_METADATA_FIELDS = setOf(
    "bundle_id",
    "content_hash",
    "version_name",
    "min_apk_version_code",
    "size_bytes",
    "sha256",
)
private const val MAX_NAME_LENGTH = 140
private const val MAX_NOTES_LENGTH = 10_000
private const val MAX_VERSION_NAME_LENGTH = 64
private const val MAX_PUBLISHED_AT_LENGTH = 64

internal data class UpdateMetadata(
    val versionName: String,
    val versionCode: Long,
    val sizeBytes: Long,
    val sha256: String,
    val notes: String,
    val name: String = "",
    val minOtaCompatible: Long = 0L,
    val publishedAt: String? = null,
)

internal data class ApkCheckResult(
    val minSupportedApkVersionCode: Long,
    val forceUpdate: Boolean,
    val release: UpdateMetadata?,
)

internal data class OtaMetadata(
    val bundleId: String,
    val contentHash: String,
    val versionName: String,
    val minApkVersionCode: Long,
    val sizeBytes: Long,
    val sha256: String,
)

internal fun updateCheckPath(currentVersionCode: Long): String {
    require(currentVersionCode in 1..Int.MAX_VALUE) { "Kode versi tidak valid." }
    return "$UPDATE_LATEST_PATH?current_version_code=$currentVersionCode"
}

internal fun updateDownloadPath(versionCode: Long): String {
    require(versionCode in 1..Int.MAX_VALUE) { "Kode versi tidak valid." }
    return "/api/method/ropi_pos_2.api.updates.download_apk?version_code=$versionCode"
}

internal fun otaPath(bundleId: String? = null): String {
    if (bundleId == null) return OTA_LATEST_PATH
    val clean = bundleId.lowercase()
    require(OTA_BUNDLE_ID.matches(clean)) { "ID bundel OTA tidak valid." }
    return "/api/method/ropi_pos_2.api.updates.download_ota_bundle?bundle_id=$clean"
}

internal fun isUpdatePath(path: String) =
    path == UPDATE_LATEST_PATH ||
        UPDATE_CHECK_PATH.matches(path) ||
        UPDATE_DOWNLOAD_PATH.matches(path) ||
        path == OTA_LATEST_PATH ||
        OTA_DOWNLOAD_PATH.matches(path)

/** Parses `ropi_pos_2.api.updates.check_apk_update`'s strict JSON envelope. */
internal fun parseApkCheck(json: String): ApkCheckResult {
    val envelope = JsonReader(json).readDocument() as? Map<*, *> ?: invalid()
    require(envelope.keys == setOf("message")) { "Metadata pembaruan tidak valid." }
    val payload = envelope["message"] as? Map<*, *> ?: invalid()
    require(payload.keys.all { it is String && it in CHECK_APK_FIELDS }) {
        "Metadata pembaruan memuat kolom tidak dikenal."
    }
    require(payload.keys.containsAll(CHECK_APK_FIELDS)) { "Metadata pembaruan tidak lengkap." }

    val minSupported = payload["min_supported_apk_version_code"] as? Long ?: invalid()
    require(minSupported in 1..Int.MAX_VALUE) { "Versi APK minimum tidak valid." }
    val forceUpdate = payload["force_update"] as? Boolean ?: invalid()
    val rawRelease = payload["release"] ?: return ApkCheckResult(minSupported, forceUpdate, null)
    val fields = rawRelease as? Map<*, *> ?: invalid()
    require(fields.keys.all { it is String && it in RELEASE_FIELDS }) {
        "Metadata rilis APK memuat kolom tidak dikenal."
    }
    require(fields.keys.containsAll(RELEASE_FIELDS)) { "Metadata rilis APK tidak lengkap." }

    val name = fields["name"] as? String ?: invalid()
    require(name.isNotBlank() && name.length <= MAX_NAME_LENGTH) { "ID rilis APK tidak valid." }
    val versionName = fields["version_name"] as? String ?: invalid()
    require(versionName.isNotBlank() && versionName.length <= MAX_VERSION_NAME_LENGTH) { "Nama versi tidak valid." }
    val versionCode = fields["version_code"] as? Long ?: invalid()
    require(versionCode in 1..Int.MAX_VALUE) { "Kode versi tidak valid." }
    val sizeBytes = fields["size_bytes"] as? Long ?: invalid()
    require(sizeBytes in 1..MAX_APK_BYTES) { "Ukuran berkas pembaruan tidak valid." }
    val rawSha = fields["sha256"] as? String ?: invalid()
    require(SHA256_HEX.matches(rawSha)) { "SHA-256 pembaruan tidak valid." }
    val minOta = fields["min_ota_compatible"] as? Long ?: invalid()
    require(minOta in 0..Int.MAX_VALUE) { "Versi OTA minimum tidak valid." }
    val rawNotes = fields["release_notes"]
    require(rawNotes == null || rawNotes is String) { "Catatan pembaruan tidak valid." }
    val notes = (rawNotes as? String).orEmpty()
    require(notes.length <= MAX_NOTES_LENGTH) { "Catatan pembaruan terlalu panjang." }
    val rawPublishedAt = fields["published_at"]
    require(rawPublishedAt == null || rawPublishedAt is String) { "Waktu publikasi tidak valid." }
    val publishedAt = (rawPublishedAt as? String)?.takeIf { it.isNotEmpty() }
    require(publishedAt == null || publishedAt.length <= MAX_PUBLISHED_AT_LENGTH) { "Waktu publikasi tidak valid." }

    return ApkCheckResult(
        minSupportedApkVersionCode = minSupported,
        forceUpdate = forceUpdate,
        release = UpdateMetadata(
            versionName = versionName,
            versionCode = versionCode,
            sizeBytes = sizeBytes,
            sha256 = rawSha.lowercase(),
            notes = notes,
            name = name,
            minOtaCompatible = minOta,
            publishedAt = publishedAt,
        ),
    )
}

/** Returns null for `{"message": null}`; rejects malformed OTA manifests. */
internal fun parseOtaLatest(json: String): OtaMetadata? {
    val envelope = JsonReader(json).readDocument() as? Map<*, *> ?: invalid()
    require(envelope.keys == setOf("message")) { "Metadata OTA tidak valid." }
    val payload = envelope["message"] ?: return null
    val fields = payload as? Map<*, *> ?: invalid()
    require(fields.keys.all { it is String && it in OTA_METADATA_FIELDS }) {
        "Metadata OTA memuat kolom tidak dikenal."
    }
    require(fields.keys.containsAll(OTA_METADATA_FIELDS)) { "Metadata OTA tidak lengkap." }

    val bundleId = (fields["bundle_id"] as? String)?.lowercase() ?: invalid()
    require(OTA_BUNDLE_ID.matches(bundleId)) { "ID bundel OTA tidak valid." }
    val contentHash = (fields["content_hash"] as? String)?.lowercase() ?: invalid()
    require(SHA256_HEX.matches(contentHash)) { "Hash konten OTA tidak valid." }
    val versionName = fields["version_name"] as? String ?: invalid()
    require(versionName.isNotBlank() && versionName.length <= MAX_VERSION_NAME_LENGTH) {
        "Nama versi OTA tidak valid."
    }
    val minApk = fields["min_apk_version_code"] as? Long ?: invalid()
    require(minApk in 1..Int.MAX_VALUE) { "Versi APK minimum tidak valid." }
    val sizeBytes = fields["size_bytes"] as? Long ?: invalid()
    require(sizeBytes in 1..MAX_OTA_ZIP_BYTES) { "Ukuran berkas OTA tidak valid." }
    val rawSha = fields["sha256"] as? String ?: invalid()
    require(SHA256_HEX.matches(rawSha)) { "SHA-256 OTA tidak valid." }

    return OtaMetadata(bundleId, contentHash, versionName, minApk, sizeBytes, rawSha.lowercase())
}

/** Reads `content_hash` from an `ota-version.json` document, or null if absent/invalid. */
internal fun parseOtaContentHash(json: String): String? {
    val fields = runCatching { JsonReader(json).readDocument() as? Map<*, *> }.getOrNull() ?: return null
    val raw = fields["content_hash"] as? String ?: return null
    return raw.lowercase().takeIf { SHA256_HEX.matches(it) }
}

/**
 * Extracts [zipFile] into [targetDir] with strict zip-slip and zip-bomb guards.
 * Requires a non-empty `index.html` at the archive root.
 */
internal fun extractZipSafely(
    zipFile: java.io.File,
    targetDir: java.io.File,
    maxFiles: Int = MAX_OTA_FILES,
    maxBytes: Long = MAX_OTA_EXTRACTED_BYTES,
) {
    if (targetDir.exists()) targetDir.deleteRecursively()
    require(targetDir.mkdirs()) { "Tidak dapat menyiapkan folder OTA." }
    val rootCanonical = targetDir.canonicalPath
    val rootPrefix = rootCanonical + java.io.File.separator
    var fileCount = 0
    var totalBytes = 0L
    val buffer = ByteArray(8192)

    java.util.zip.ZipInputStream(zipFile.inputStream().buffered()).use { zis ->
        while (true) {
            val entry = zis.nextEntry ?: break
            val name = entry.name
            require(
                name.isNotBlank() &&
                    !name.startsWith("/") &&
                    !name.startsWith("\\") &&
                    !name.contains('\\') &&
                    !name.contains(".."),
            ) { "Path berkas OTA tidak aman: $name" }

            val outFile = java.io.File(targetDir, name)
            val canonical = outFile.canonicalPath
            require(canonical == rootCanonical || canonical.startsWith(rootPrefix)) {
                "Berkas OTA keluar dari direktori tujuan."
            }

            if (entry.isDirectory) {
                outFile.mkdirs()
            } else {
                fileCount++
                require(fileCount <= maxFiles) { "Jumlah berkas OTA terlalu banyak." }
                outFile.parentFile?.mkdirs()
                java.io.FileOutputStream(outFile).use { fos ->
                    while (true) {
                        val read = zis.read(buffer)
                        if (read < 0) break
                        totalBytes += read
                        require(totalBytes <= maxBytes) { "Ukuran ekstrak OTA melebihi batas." }
                        fos.write(buffer, 0, read)
                    }
                }
            }
            zis.closeEntry()
        }
    }

    val indexFile = java.io.File(targetDir, "index.html")
    require(indexFile.isFile && indexFile.length() > 0L) {
        "Bundel OTA tidak memiliki index.html yang valid."
    }
}

internal fun isNewer(metadata: UpdateMetadata, installedVersionCode: Long) =
    metadata.versionCode > installedVersionCode

internal fun requireUpdateStatus(status: Int) {
    require(status == 200) {
        if (status in 300..399) "Server mengalihkan permintaan pembaruan."
        else "Server menolak permintaan pembaruan ($status)."
    }
}

/** Streams [input] to [output], rejecting any byte beyond the manifest size and any digest mismatch. */
internal fun copyVerified(
    input: InputStream,
    output: OutputStream,
    expectedSize: Long,
    expectedSha256: String,
    limit: Long = MAX_APK_BYTES,
): Long {
    require(expectedSize in 1..limit) { "Ukuran berkas pembaruan tidak valid." }
    val digest = MessageDigest.getInstance("SHA-256")
    val buffer = ByteArray(8192)
    var total = 0L
    while (true) {
        val read = input.read(buffer)
        if (read < 0) break
        total += read
        require(total <= expectedSize) { "Berkas pembaruan lebih besar dari metadata." }
        digest.update(buffer, 0, read)
        output.write(buffer, 0, read)
    }
    require(total == expectedSize) { "Ukuran berkas pembaruan tidak cocok." }
    val actual = digest.digest().joinToString("") { "%02x".format(it) }
    require(actual == expectedSha256.lowercase()) { "SHA-256 berkas pembaruan tidak cocok." }
    return total
}

internal fun signersMatch(installed: Set<String>, archive: Set<String>) =
    installed.isNotEmpty() && archive.isNotEmpty() && archive == installed

/** First resolved package allowed to install apps; the system installer holds INSTALL_PACKAGES. */
internal fun trustedInstallerPackage(candidates: List<String>, canInstall: (String) -> Boolean): String? =
    candidates.firstOrNull(canInstall)

private fun invalid(): Nothing = throw IllegalArgumentException("Metadata pembaruan tidak valid.")

/** Minimal strict JSON reader: objects, integers, strings, booleans, and null; no duplicate keys. */
private class JsonReader(private val text: String) {
    private var index = 0

    fun readDocument(): Any? {
        val value = value()
        skipWhitespace()
        require(index == text.length) { "Metadata pembaruan memuat data tambahan." }
        return value
    }

    private fun value(): Any? {
        skipWhitespace()
        require(index < text.length) { "Metadata pembaruan tidak lengkap." }
        return when (val char = text[index]) {
            '{' -> readObject()
            '"' -> readString()
            't' -> readLiteral("true", true)
            'f' -> readLiteral("false", false)
            'n' -> readLiteral("null", null)
            else -> if (char == '-' || char.isDigit()) readInteger() else invalid()
        }
    }

    private fun readObject(): Map<String, Any?> {
        index++
        val members = LinkedHashMap<String, Any?>()
        skipWhitespace()
        if (index < text.length && text[index] == '}') {
            index++
            return members
        }
        while (true) {
            skipWhitespace()
            require(index < text.length && text[index] == '"') { "Metadata pembaruan tidak valid." }
            val key = readString()
            skipWhitespace()
            require(index < text.length && text[index] == ':') { "Metadata pembaruan tidak valid." }
            index++
            require(!members.containsKey(key)) { "Metadata pembaruan memuat kunci ganda." }
            members[key] = value()
            skipWhitespace()
            require(index < text.length) { "Metadata pembaruan tidak lengkap." }
            when (text[index++]) {
                ',' -> continue
                '}' -> return members
                else -> invalid()
            }
        }
    }

    private fun readString(): String {
        index++
        val builder = StringBuilder()
        while (true) {
            require(index < text.length) { "Metadata pembaruan tidak valid." }
            val char = text[index++]
            when {
                char == '"' -> return builder.toString()
                char == '\\' -> {
                    require(index < text.length) { "Metadata pembaruan tidak valid." }
                    when (text[index++]) {
                        '"', '\\', '/' -> builder.append(text[index - 1])
                        'b' -> builder.append('\b')
                        'f' -> builder.append('\u000C')
                        'n' -> builder.append('\n')
                        'r' -> builder.append('\r')
                        't' -> builder.append('\t')
                        'u' -> {
                            require(index + 4 <= text.length) { "Metadata pembaruan tidak valid." }
                            val code = text.substring(index, index + 4).toIntOrNull(16) ?: invalid()
                            builder.append(code.toChar())
                            index += 4
                        }
                        else -> invalid()
                    }
                }
                char < ' ' -> invalid()
                else -> builder.append(char)
            }
        }
    }

    private fun readInteger(): Long {
        val start = index
        if (text[index] == '-') index++
        require(index < text.length && text[index].isDigit()) { "Metadata pembaruan tidak valid." }
        if (text[index] == '0') index++
        else while (index < text.length && text[index].isDigit()) index++
        require(index == text.length || text[index] !in ".eE") { "Metadata pembaruan hanya menerima bilangan bulat." }
        return text.substring(start, index).toLongOrNull() ?: invalid()
    }

    private fun readLiteral(word: String, result: Any?): Any? {
        require(text.startsWith(word, index)) { "Metadata pembaruan tidak valid." }
        index += word.length
        return result
    }

    private fun skipWhitespace() {
        while (index < text.length && text[index] in " \t\n\r") index++
    }
}
