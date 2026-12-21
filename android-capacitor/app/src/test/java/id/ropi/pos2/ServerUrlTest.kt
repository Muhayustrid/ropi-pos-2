package id.ropi.pos2

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ServerUrlTest {
    @Test fun releaseModeStrictlyRequiresHttps() {
        assertNull(ServerUrl.normalize("http://pos2.example.id", allowCleartext = false))
        assertNull(ServerUrl.normalize("http://10.0.2.2:8006/ropi-pos-2/", allowCleartext = false))
        assertEquals("https://pos2.example.id", ServerUrl.normalize("https://POS2.Example.ID", allowCleartext = false))
        assertEquals("https://pos2.example.id", ServerUrl.normalize("https://pos2.example.id:443/", allowCleartext = false))
        assertEquals("https://pos2.example.id:8443", ServerUrl.normalize("https://pos2.example.id:8443/ropi-pos-2", allowCleartext = false))
    }

    @Test fun debugModeAllowsCleartextHttp() {
        assertEquals("http://dev.localhost:8006", ServerUrl.normalize("http://dev.localhost:8006/ropi-pos-2/", allowCleartext = true))
        assertEquals("http://10.0.2.2", ServerUrl.normalize("http://10.0.2.2:80", allowCleartext = true))
        assertEquals("https://pos2.example.id", ServerUrl.normalize("https://pos2.example.id/ropi-pos-2", allowCleartext = true))
        assertNull(ServerUrl.normalize("ftp://pos2.example.id", allowCleartext = true))
        assertNull(ServerUrl.normalize("javascript:alert(1)", allowCleartext = true))
    }

    @Test fun allowsOnlyRopiPos2Paths() {
        for (path in listOf("", "/", "/ropi-pos-2", "/ropi-pos-2/")) {
            assertEquals(
                "https://pos2.example.id",
                ServerUrl.normalize("https://pos2.example.id$path", allowCleartext = false),
            )
        }
        for (bad in listOf(
            "https://pos2.example.id/pos",
            "https://pos2.example.id/pos/",
            "https://pos2.example.id/admin",
            "https://pos2.example.id/desk",
            "https://pos2.example.id/ropi-pos-2/settings",
            "https://pos2.example.id/ropi-pos-2?x=1",
            "https://pos2.example.id/ropi-pos-2#top",
            "https://user:pass@pos2.example.id/ropi-pos-2",
            "https://pos2.example.id:99999/ropi-pos-2",
            "https://pos2.example.id:0/ropi-pos-2",
            "",
        )) {
            assertNull(bad, ServerUrl.normalize(bad, allowCleartext = true))
        }
    }
}
