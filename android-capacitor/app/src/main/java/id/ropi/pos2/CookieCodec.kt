package id.ropi.pos2

import java.net.HttpCookie
import java.net.URI
import java.nio.charset.StandardCharsets

/**
 * Lossless-enough serialization for the cookie jar. Frappe needs name, value,
 * host and path; fields are base64 so values can never smuggle separators.
 */
internal object CookieCodec {
    private const val VERSION = "v1"

    fun encode(cookies: List<HttpCookie>, now: Long = System.currentTimeMillis()): ByteArray {
        val rows = cookies.filterNot { it.hasExpired() }.map { cookie ->
            val maxAge = cookie.maxAge
            // Absolute deadline so a restart cannot reset a server cookie's TTL.
            val expiresAt = if (maxAge >= 0) now + maxAge * 1000 else 0
            listOf(
                cookie.name,
                cookie.value,
                cookie.domain.orEmpty(),
                cookie.path.orEmpty(),
                maxAge.toString(),
                if (cookie.secure) "1" else "0",
                if (cookie.isHttpOnly) "1" else "0",
                cookie.version.toString(),
                expiresAt.toString(),
            ).joinToString("|") { field ->
                Base64Text.encode(field.toByteArray(StandardCharsets.UTF_8))
            }
        }
        return (listOf(VERSION) + rows).joinToString("\n").toByteArray(StandardCharsets.UTF_8)
    }

    fun decode(bytes: ByteArray, now: Long = System.currentTimeMillis()): List<HttpCookie> {
        val lines = String(bytes, StandardCharsets.UTF_8).split('\n')
        if (lines.firstOrNull() != VERSION) return emptyList()
        return lines.drop(1).mapNotNull { line ->
            runCatching {
                val parts = line.split('|').map {
                    String(Base64Text.decode(it), StandardCharsets.UTF_8)
                }
                require(parts.size == 9 && parts[0].isNotBlank())
                val maxAge = parts[4].toLong()
                val expiresAt = parts[8].toLong()
                if (expiresAt in 1 until now) return@runCatching null
                val cookie = HttpCookie(parts[0], parts[1])
                cookie.domain = parts[2].ifBlank { null }
                cookie.path = parts[3].ifBlank { null }
                cookie.secure = parts[5] == "1"
                cookie.isHttpOnly = parts[6] == "1"
                cookie.version = parts[7].toInt()
                cookie.maxAge =
                    if (maxAge >= 0) {
                        val remaining = (expiresAt - now) / 1000
                        remaining.coerceAtLeast(1)
                    } else {
                        -1
                    }
                cookie
            }.getOrNull()
        }
    }
}

/** Host-only and domain cookies, path prefix, and the secure flag. */
internal fun cookiesFor(cookies: Collection<HttpCookie>, uri: URI): List<HttpCookie> {
    val host = uri.host?.lowercase() ?: return emptyList()
    val path = uri.path.orEmpty().ifBlank { "/" }
    return cookies.filter { cookie ->
        !cookie.hasExpired() &&
            domainMatches(host, cookie.domain) &&
            pathMatches(path, cookie.path) &&
            (!cookie.secure || uri.scheme.equals("https", true))
    }
}

private fun domainMatches(host: String, domain: String?): Boolean {
    val target = domain?.trim()?.lowercase()?.removePrefix(".") ?: return true
    return host == target || host.endsWith(".$target")
}

private fun pathMatches(path: String, cookiePath: String?): Boolean {
    val target = cookiePath?.ifBlank { "/" } ?: "/"
    if (target == "/") return true
    if (!path.startsWith(target)) return false
    return path.length == target.length || target.endsWith("/") || path[target.length] == '/'
}
