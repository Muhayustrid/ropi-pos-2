package id.ropi.pos2

import java.io.FilterInputStream
import java.io.InputStream
import java.net.HttpURLConnection
import java.util.Locale

/**
 * Policy for proxying authenticated `/files/` and `/private/files/` subresource
 * requests inside Android WebView while blocking top-level navigation and active markup.
 */
internal object MediaProxyPolicy {
    private val ALLOWED_MEDIA_TYPES = setOf(
        "image/png",
        "image/jpeg",
        "image/jpg",
        "image/gif",
        "image/webp",
        "image/bmp",
        "image/avif",
        "video/mp4",
        "video/webm",
        "video/quicktime",
        "video/ogg",
        "video/3gpp",
        "video/x-matroska",
        "audio/mpeg",
        "audio/mp4",
        "audio/webm",
        "audio/ogg",
        "audio/wav",
    )

    private val SAFE_EXTENSION_FALLBACKS = mapOf(
        "jpg" to "image/jpeg",
        "jpeg" to "image/jpeg",
        "png" to "image/png",
        "webp" to "image/webp",
        "gif" to "image/gif",
        "bmp" to "image/bmp",
        "avif" to "image/avif",
        "mp4" to "video/mp4",
        "webm" to "video/webm",
        "mov" to "video/quicktime",
        "ogv" to "video/ogg",
        "3gp" to "video/3gpp",
    )

    private val FORWARDED_REQUEST_HEADERS = setOf("range", "if-range", "accept")

    fun isInterceptableMediaRequest(
        isForMainFrame: Boolean,
        method: String?,
        scheme: String?,
        authority: String?,
        encodedPath: String?,
    ): Boolean {
        if (isForMainFrame) return false
        if (!method.equals("GET", ignoreCase = true)) return false
        if (!scheme.equals("https", ignoreCase = true)) return false
        if (authority != APP_HOST) return false
        val path = encodedPath.orEmpty()
        return path.startsWith("/files/") || path.startsWith("/private/files/")
    }

    fun resolveSafeMediaMimeType(rawContentType: String?, path: String): String? {
        val normalized = rawContentType.orEmpty().substringBefore(';').trim().lowercase(Locale.ROOT)
        if (normalized in ALLOWED_MEDIA_TYPES) return normalized
        if (normalized.isEmpty() || normalized == "application/octet-stream") {
            val ext = path.substringAfterLast('/', "")
                .substringAfterLast('.', "")
                .lowercase(Locale.ROOT)
            return SAFE_EXTENSION_FALLBACKS[ext]
        }
        return null
    }

    fun forwardRequestHeaders(requestHeaders: Map<String, String>?): Map<String, String> {
        if (requestHeaders.isNullOrEmpty()) return emptyMap()
        val forwarded = LinkedHashMap<String, String>()
        for ((key, value) in requestHeaders) {
            val lower = key.lowercase(Locale.ROOT)
            if (lower in FORWARDED_REQUEST_HEADERS && value.isNotBlank()) {
                forwarded[lower] = value
            }
        }
        return forwarded
    }

    fun headerCaseInsensitive(headers: Map<String, String>?, targetName: String): String? {
        if (headers.isNullOrEmpty()) return null
        return headers.entries.firstOrNull { it.key.equals(targetName, ignoreCase = true) }?.value
    }

    fun securityHeaders(): MutableMap<String, String> = linkedMapOf(
        "X-Content-Type-Options" to "nosniff",
        "Content-Security-Policy" to "default-src 'none'; sandbox",
    )

    fun reasonPhraseFor(status: Int): String = when (status) {
        200 -> "OK"
        206 -> "Partial Content"
        304 -> "Not Modified"
        400 -> "Bad Request"
        401 -> "Unauthorized"
        403 -> "Forbidden"
        404 -> "Not Found"
        415 -> "Unsupported Media Type"
        416 -> "Range Not Satisfiable"
        502 -> "Bad Gateway"
        else -> "Error"
    }
}

/**
 * Wraps an active [HttpURLConnection] stream so closing the WebResourceResponse
 * disconnects the underlying socket cleanly.
 */
internal class DisconnectingInputStream(
    input: InputStream,
    private val connection: HttpURLConnection,
) : FilterInputStream(input) {
    @Volatile
    private var closed = false

    override fun close() {
        if (closed) return
        closed = true
        try {
            super.close()
        } finally {
            connection.disconnect()
        }
    }
}
