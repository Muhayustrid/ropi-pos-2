package id.ropi.pos2

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PrinterContractTest {
    @Test fun exactHttpsOrigin() {
        val allowed = setOf("https://pos2.example:8443")
        assertEquals("https://pos2.example:8443", ServerUrl.parse("https://POS2.example:8443/ropi-pos-2", allowed, allowCleartext = false))
        for (url in listOf(
            "http://pos2.example:8443",
            "https://pos2.example",
            "https://pos2.example.evil:8443",
            "https://a@pos2.example:8443",
            "https://pos2.example:8443/ropi-pos-2?x=1",
            "https://pos2.example:8443/ropi-pos-2#x",
            "https://pos2.example:8443/desk",
        )) {
            assertNull(url, ServerUrl.parse(url, allowed, allowCleartext = false))
        }
        assertNull(ServerUrl.parse("https://pos2.example:8443", emptySet(), allowCleartext = false))
    }

    @Test fun frappeRequestsStayOnSelectedOrigin() {
        val origin = "https://pos2.example:8443"
        assertEquals("$origin/api/method/ropi_pos_2.api.auth.login", frappeUrl(origin, "/api/method/ropi_pos_2.api.auth.login").toString())
        for (path in listOf(
            "//other.example/api/method/ropi_pos_2.api.auth.login",
            "https://other.example/api/method/ropi_pos_2.api.auth.login",
            "/api/method/../private",
            "/api/method/%2e%2e/private",
            "/files/private",
            "/api/method/ropi_pos_2.api.auth.login#fragment",
        )) {
            assertTrue(path, runCatching { frappeUrl(origin, path) }.isFailure)
        }
    }

    @Test fun frappeFilesStayOnSelectedOriginWithoutTraversal() {
        val origin = "https://pos2.example:8443"
        assertEquals("$origin/files/roti%20manis.png", frappeFileUrl(origin, "/files/roti%20manis.png").toString())
        assertEquals("$origin/files/AIR%20MINERAL%20CRYSTALIN.jpg", frappeFileUrl(origin, "/files/AIR MINERAL CRYSTALIN.jpg").toString())
        assertEquals("$origin/files/foto(1).jpg", frappeFileUrl(origin, "/files/foto(1).jpg").toString())
        assertEquals("$origin/private/files/struk.pdf", frappeFileUrl(origin, "/private/files/struk.pdf").toString())
        for (path in listOf(
            "//other.example/files/a.png",
            "https://other.example/files/a.png",
            "/api/method/ropi_pos_2.api.auth.login",
            "/files/../private/files/a",
            "/files/%2e%2e/private/files/a",
            "/private/files/a?x=1",
            "/files/a#x",
            "/files/a\\\\b.png",
        )) {
            assertTrue(path, runCatching { frappeFileUrl(origin, path) }.isFailure)
        }
    }

    @Test fun pacedChunksAndFeed() {
        val offsets = mutableListOf<Pair<Int, Int>>()
        val delays = mutableListOf<Long>()
        writePaced(ByteArray(4001), { offset, size -> offsets.add(offset to size) }, delays::add)
        assertEquals(listOf(0 to 2000, 2000 to 2000, 4000 to 1), offsets)
        assertEquals(listOf(40L, 40L, 1200L), delays)
        delays.clear()
        writePaced(ByteArray(200) { 10 }, { _, _ -> }, delays::add)
        assertEquals(listOf(12000L), delays)
        assertEquals("00001101-0000-1000-8000-00805f9b34fb", SPP_UUID.toString())
        assertArrayEquals(byteArrayOf(27, 112, 0, 25, -6), drawerBytes(2))
        assertArrayEquals(byteArrayOf(27, 112, 1, 25, -6), drawerBytes(5))
    }

    @Test fun identifiesUtf8TextContentTypes() {
        assertTrue(isUtf8TextContentType("application/json"))
        assertTrue(isUtf8TextContentType("application/json; charset=utf-8"))
        assertTrue(isUtf8TextContentType("text/plain; charset=utf-8"))
        assertFalse(isUtf8TextContentType("image/png"))
        assertFalse(isUtf8TextContentType("application/pdf"))
        assertFalse(isUtf8TextContentType("application/octet-stream"))
    }
}
