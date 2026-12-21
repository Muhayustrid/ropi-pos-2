package id.ropi.pos2

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class FrappeMediaProxyTest {
    @Test
    fun interceptsOnlySubresourceGetRequestsOnAppHostFilesPaths() {
        assertEquals("ropi-pos-2.app", APP_HOST)
        assertTrue(
            MediaProxyPolicy.isInterceptableMediaRequest(
                isForMainFrame = false,
                method = "GET",
                scheme = "https",
                authority = APP_HOST,
                encodedPath = "/private/files/product_1.jpg",
            ),
        )
        assertTrue(
            MediaProxyPolicy.isInterceptableMediaRequest(
                isForMainFrame = false,
                method = "get",
                scheme = "https",
                authority = APP_HOST,
                encodedPath = "/files/product.png",
            ),
        )
        assertFalse(
            MediaProxyPolicy.isInterceptableMediaRequest(
                isForMainFrame = true,
                method = "GET",
                scheme = "https",
                authority = APP_HOST,
                encodedPath = "/private/files/product_1.jpg",
            ),
        )
        assertFalse(
            MediaProxyPolicy.isInterceptableMediaRequest(
                isForMainFrame = false,
                method = "POST",
                scheme = "https",
                authority = APP_HOST,
                encodedPath = "/private/files/product_1.jpg",
            ),
        )
        assertFalse(
            MediaProxyPolicy.isInterceptableMediaRequest(
                isForMainFrame = false,
                method = "GET",
                scheme = "https",
                authority = "evil.example",
                encodedPath = "/files/a.jpg",
            ),
        )
        assertFalse(
            MediaProxyPolicy.isInterceptableMediaRequest(
                isForMainFrame = false,
                method = "GET",
                scheme = "http",
                authority = APP_HOST,
                encodedPath = "/files/a.jpg",
            ),
        )
        assertFalse(
            MediaProxyPolicy.isInterceptableMediaRequest(
                isForMainFrame = false,
                method = "GET",
                scheme = "https",
                authority = APP_HOST,
                encodedPath = "/api/method/ping",
            ),
        )
    }

    @Test
    fun allowsRasterImagesAndVideoWhileBlockingActiveMarkup() {
        assertEquals("image/jpeg", MediaProxyPolicy.resolveSafeMediaMimeType("image/jpeg; charset=binary", "/private/files/a.jpg"))
        assertEquals("image/png", MediaProxyPolicy.resolveSafeMediaMimeType("image/png", "/files/a.png"))
        assertEquals("video/mp4", MediaProxyPolicy.resolveSafeMediaMimeType("video/mp4", "/private/files/v.mp4"))
        assertEquals("video/webm", MediaProxyPolicy.resolveSafeMediaMimeType("video/webm", "/private/files/v.webm"))

        assertEquals("video/webm", MediaProxyPolicy.resolveSafeMediaMimeType("application/octet-stream", "/private/files/clip.webm"))
        assertEquals("image/jpeg", MediaProxyPolicy.resolveSafeMediaMimeType("", "/private/files/photo.JPG"))

        assertNull(MediaProxyPolicy.resolveSafeMediaMimeType("image/svg+xml", "/files/icon.svg"))
        assertNull(MediaProxyPolicy.resolveSafeMediaMimeType("text/html", "/files/page.html"))
        assertNull(MediaProxyPolicy.resolveSafeMediaMimeType("text/html; charset=utf-8", "/private/files/photo.jpg"))
        assertNull(MediaProxyPolicy.resolveSafeMediaMimeType("application/javascript", "/files/app.js"))
        assertNull(MediaProxyPolicy.resolveSafeMediaMimeType("application/octet-stream", "/files/evil.html"))
        assertNull(MediaProxyPolicy.resolveSafeMediaMimeType("application/octet-stream", "/files/vector.svg"))
    }

    @Test
    fun forwardsOnlySafeMediaHeadersAndAlwaysReturnsNonEmptyReasonPhrase() {
        val forwarded = MediaProxyPolicy.forwardRequestHeaders(
            mapOf(
                "Range" to "bytes=0-1023",
                "If-Range" to "\"etag-1\"",
                "Accept" to "video/webm,video/mp4,*/*",
                "Cookie" to "sid=attacker",
                "Authorization" to "Bearer evil",
            ),
        )
        assertEquals(
            mapOf(
                "range" to "bytes=0-1023",
                "if-range" to "\"etag-1\"",
                "accept" to "video/webm,video/mp4,*/*",
            ),
            forwarded,
        )
        for (status in listOf(200, 206, 304, 400, 401, 403, 404, 415, 416, 502, 599)) {
            assertTrue("Empty reason phrase for $status", MediaProxyPolicy.reasonPhraseFor(status).isNotBlank())
        }
        val sec = MediaProxyPolicy.securityHeaders()
        assertEquals("nosniff", sec["X-Content-Type-Options"])
        assertTrue(sec["Content-Security-Policy"].orEmpty().contains("sandbox"))
    }
}
