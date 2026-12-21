package id.ropi.pos2

import org.junit.Assert.assertEquals
import org.junit.Test

class RequestHeadersTest {
    @Test fun allowsOnlyMinimalRequiredHeaders() {
        val forwarded = RequestHeaders.forward(
            mapOf(
                "Accept" to "application/json",
                "Content-Type" to "application/json",
                "X-Frappe-CSRF-Token" to "csrf-token",
            ),
        )
        assertEquals(
            mapOf(
                "accept" to "application/json",
                "content-type" to "application/json",
                "x-frappe-csrf-token" to "csrf-token",
            ),
            forwarded,
        )
    }

    @Test fun stripsSensitiveAndUnknownHeaders() {
        assertEquals(
            emptyMap<String, String>(),
            RequestHeaders.forward(
                mapOf(
                    "authorization" to "Bearer x",
                    "cookie" to "sid=1",
                    "x-pos-device-proof" to "sig",
                    "x-custom" to "value",
                ),
            ),
        )
    }
}
