package id.ropi.pos2

import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.util.Locale
import javax.net.ssl.HttpsURLConnection

internal object ServerUrl {
    private val ALLOWED_PATHS = setOf("", "/", "/ropi-pos-2", "/ropi-pos-2/")

    fun normalize(input: String, allowCleartext: Boolean = BuildConfig.DEBUG): String? {
        val url = runCatching { URI(input.trim()) }.getOrNull() ?: return null
        val host = url.host?.lowercase(Locale.ROOT) ?: return null
        val scheme = url.scheme?.lowercase(Locale.ROOT) ?: return null
        val allowedScheme = scheme == "https" || (allowCleartext && scheme == "http")
        if (!allowedScheme ||
            url.rawUserInfo != null ||
            url.rawQuery != null ||
            url.rawFragment != null ||
            url.rawPath !in ALLOWED_PATHS ||
            (url.port != -1 && url.port !in 1..65535)
        ) {
            return null
        }
        val defaultPort = if (scheme == "https") 443 else 80
        val portSuffix = if (url.port == -1 || url.port == defaultPort) "" else ":${url.port}"
        return "$scheme://$host$portSuffix"
    }

    fun parse(input: String, allowed: Set<String>, allowCleartext: Boolean = BuildConfig.DEBUG): String? =
        normalize(input, allowCleartext)?.takeIf { it in allowed }
}

internal fun pingOrigin(origin: String): Boolean = runCatching {
    if (ServerUrl.normalize(origin, BuildConfig.DEBUG) != origin) return false
    val rawConnection = URL("$origin/api/method/ping").openConnection()
    if (!BuildConfig.DEBUG && rawConnection !is HttpsURLConnection) return false
    val connection = rawConnection as HttpURLConnection
    try {
        connection.connectTimeout = 7000
        connection.readTimeout = 7000
        connection.instanceFollowRedirects = false
        connection.responseCode == 200 && connection.inputStream.bufferedReader().use { reader ->
            val buf = CharArray(1024)
            var total = 0
            while (total < buf.size) {
                val read = reader.read(buf, total, buf.size - total)
                if (read < 0) break
                total += read
            }
            total > 0 && JSONObject(String(buf, 0, total)).optString("message") == "pong"
        }
    } finally {
        connection.disconnect()
    }
}.getOrDefault(false)
