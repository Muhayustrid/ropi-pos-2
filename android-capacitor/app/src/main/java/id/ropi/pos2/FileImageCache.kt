package id.ropi.pos2

import java.io.File
import java.nio.charset.StandardCharsets
import java.security.MessageDigest
import java.util.Locale
import java.util.concurrent.locks.ReentrantReadWriteLock
import kotlin.concurrent.read
import kotlin.concurrent.write

internal data class CachedImageEntry(
    val contentType: String,
    val bytes: ByteArray,
    val etag: String?,
    val lastModified: String?,
    val expiresAtMs: Long,
) {
    fun isFresh(nowMs: Long): Boolean = nowMs < expiresAtMs
}

internal object ImageCachePolicy {
    private val IMAGE_TYPES = setOf(
        "image/png",
        "image/jpeg",
        "image/jpg",
        "image/gif",
        "image/webp",
        "image/bmp",
        "image/avif",
    )

    internal const val DEFAULT_TTL_MS = 5 * 60 * 1000L
    internal const val MAX_TTL_MS = 12 * 60 * 60 * 1000L
    internal const val MAX_ENTRY_BYTES = 4 * 1024 * 1024
    internal const val MAX_TOTAL_BYTES = 40 * 1024 * 1024L

    fun normalizeContentType(raw: String?): String =
        raw.orEmpty().substringBefore(';').trim().lowercase(Locale.ROOT)

    fun isCacheableContentType(raw: String?): Boolean =
        normalizeContentType(raw) in IMAGE_TYPES

    fun shouldStore(cacheControl: String?): Boolean {
        val value = cacheControl.orEmpty().lowercase(Locale.ROOT)
        return "no-store" !in value
    }

    fun computeExpiresAt(nowMs: Long, cacheControl: String?): Long {
        val value = cacheControl.orEmpty().lowercase(Locale.ROOT)
        if ("no-cache" in value || "max-age=0" in value) return nowMs
        val match = Regex("""max-age=(\d+)""").find(value)
        val seconds = match?.groupValues?.get(1)?.toLongOrNull()
        val ttlMs = if (seconds != null) {
            (seconds * 1000L).coerceIn(0L, MAX_TTL_MS)
        } else {
            DEFAULT_TTL_MS
        }
        return nowMs + ttlMs
    }
}

/**
 * Disk-backed raster image cache scoped by server origin and account session.
 */
internal class FileImageCache(
    private val rootDir: File,
    private val maxTotalBytes: Long = ImageCachePolicy.MAX_TOTAL_BYTES,
    private val clock: () -> Long = { System.currentTimeMillis() },
) {
    private val rwLock = ReentrantReadWriteLock()
    private var trackedBytes: Long = -1L

    private fun sha256Hex(value: String): String {
        val digest = MessageDigest.getInstance("SHA-256")
            .digest(value.toByteArray(StandardCharsets.UTF_8))
        return digest.joinToString("") { "%02x".format(it) }
    }

    private fun entryBase(scopeKey: String, path: String): Pair<File, File> {
        val key = sha256Hex("$scopeKey\u0000$path")
        val dataFile = File(rootDir, "$key.bin")
        val metaFile = File(rootDir, "$key.meta")
        return dataFile to metaFile
    }

    fun read(scopeKey: String, path: String): CachedImageEntry? {
        if (scopeKey.isBlank() || path.isBlank()) return null
        return rwLock.read {
            val (dataFile, metaFile) = entryBase(scopeKey, path)
            if (!dataFile.isFile || !metaFile.isFile) return@read null
            runCatching {
                val lines = metaFile.readText(StandardCharsets.UTF_8).split('\n')
                if (lines.size < 4) return@read null
                val contentType = lines[0]
                if (!ImageCachePolicy.isCacheableContentType(contentType)) return@read null
                val expiresAt = lines[1].toLongOrNull() ?: return@read null
                val etag = lines[2].ifEmpty { null }
                val lastModified = lines[3].ifEmpty { null }
                val bytes = dataFile.readBytes()
                CachedImageEntry(
                    contentType = contentType,
                    bytes = bytes,
                    etag = etag,
                    lastModified = lastModified,
                    expiresAtMs = expiresAt,
                )
            }.getOrNull()
        }
    }

    fun write(
        scopeKey: String,
        path: String,
        contentType: String?,
        bytes: ByteArray,
        cacheControl: String?,
        etag: String?,
        lastModified: String?,
    ) {
        if (scopeKey.isBlank() || path.isBlank()) return
        val normalizedType = ImageCachePolicy.normalizeContentType(contentType)
        if (!ImageCachePolicy.isCacheableContentType(normalizedType)) return
        if (!ImageCachePolicy.shouldStore(cacheControl)) return
        if (bytes.isEmpty() || bytes.size > ImageCachePolicy.MAX_ENTRY_BYTES) return

        rwLock.write {
            runCatching {
                if (!rootDir.exists()) rootDir.mkdirs()
                val (dataFile, metaFile) = entryBase(scopeKey, path)
                val previousSize = if (dataFile.isFile) dataFile.length() else 0L
                val tmpData = File(rootDir, "${dataFile.name}.tmp")
                val tmpMeta = File(rootDir, "${metaFile.name}.tmp")
                val now = clock()
                val expiresAt = ImageCachePolicy.computeExpiresAt(now, cacheControl)
                tmpData.writeBytes(bytes)
                tmpMeta.writeText(
                    listOf(
                        normalizedType,
                        expiresAt.toString(),
                        etag.orEmpty().replace("\n", "").replace("\r", ""),
                        lastModified.orEmpty().replace("\n", "").replace("\r", ""),
                    ).joinToString("\n"),
                    StandardCharsets.UTF_8,
                )
                if (!tmpData.renameTo(dataFile)) {
                    dataFile.delete()
                    tmpData.renameTo(dataFile)
                }
                if (!tmpMeta.renameTo(metaFile)) {
                    metaFile.delete()
                    tmpMeta.renameTo(metaFile)
                }
                dataFile.setLastModified(now)
                metaFile.setLastModified(now)
                if (trackedBytes < 0L) {
                    val dataFiles = rootDir.listFiles { file -> file.isFile && file.name.endsWith(".bin") }
                    trackedBytes = dataFiles?.sumOf { it.length() } ?: 0L
                } else {
                    trackedBytes = (trackedBytes - previousSize + bytes.size.toLong()).coerceAtLeast(0L)
                }
                if (trackedBytes > maxTotalBytes) {
                    trimLocked()
                }
            }
        }
    }

    fun refreshMetadata(
        scopeKey: String,
        path: String,
        existing: CachedImageEntry,
        cacheControl: String?,
        etag: String?,
        lastModified: String?,
    ): CachedImageEntry {
        val now = clock()
        val updated = existing.copy(
            etag = etag ?: existing.etag,
            lastModified = lastModified ?: existing.lastModified,
            expiresAtMs = ImageCachePolicy.computeExpiresAt(now, cacheControl),
        )
        if (ImageCachePolicy.shouldStore(cacheControl)) {
            write(
                scopeKey = scopeKey,
                path = path,
                contentType = updated.contentType,
                bytes = updated.bytes,
                cacheControl = cacheControl,
                etag = updated.etag,
                lastModified = updated.lastModified,
            )
        }
        return updated
    }

    fun clearAll() {
        rwLock.write {
            runCatching {
                rootDir.listFiles()?.forEach { it.delete() }
                trackedBytes = 0L
            }
        }
    }

    private fun trimLocked() {
        val dataFiles = rootDir.listFiles { file -> file.isFile && file.name.endsWith(".bin") } ?: return
        var total = dataFiles.sumOf { it.length() }
        if (total <= maxTotalBytes) {
            trackedBytes = total
            return
        }
        val sorted = dataFiles.sortedBy { it.lastModified() }
        for (file in sorted) {
            if (total <= maxTotalBytes) break
            total -= file.length()
            file.delete()
            File(rootDir, file.name.removeSuffix(".bin") + ".meta").delete()
        }
        trackedBytes = total.coerceAtLeast(0L)
    }
}
