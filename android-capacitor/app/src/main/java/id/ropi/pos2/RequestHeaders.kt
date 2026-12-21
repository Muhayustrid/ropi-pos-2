package id.ropi.pos2

/**
 * Minimal allowlist for headers that may cross the JS bridge into native HTTP
 * requests so the WebView can never spoof Cookie, Authorization, or arbitrary headers.
 */
internal object RequestHeaders {
    val ALLOWED = setOf(
        "accept",
        "content-type",
        "x-frappe-csrf-token",
    )

    /** Allowed headers with lower-cased names. */
    fun forward(headers: Map<String, String>): Map<String, String> =
        headers.entries
            .filter { it.key.lowercase() in ALLOWED }
            .associate { it.key.lowercase() to it.value }
}
