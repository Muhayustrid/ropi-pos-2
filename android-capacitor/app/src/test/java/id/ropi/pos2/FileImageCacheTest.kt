package id.ropi.pos2

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class FileImageCacheTest {
    @Rule
    @JvmField
    val tempFolder = TemporaryFolder()

    @Test
    fun isolatesEntriesByOriginAndSessionScope() {
        val now = 1_000_000L
        val cache = FileImageCache(tempFolder.newFolder("img-cache"), clock = { now })
        val bytesA = byteArrayOf(1, 2, 3, 4)
        val bytesB = byteArrayOf(9, 8, 7, 6)

        cache.write("https://server-a.example|sid=1", "/files/roti.png", "image/png", bytesA, "max-age=600", "\"e1\"", null)
        cache.write("https://server-b.example|sid=1", "/files/roti.png", "image/png", bytesB, "max-age=600", "\"e2\"", null)

        val hitA = cache.read("https://server-a.example|sid=1", "/files/roti.png")
        val hitB = cache.read("https://server-b.example|sid=1", "/files/roti.png")
        val crossAccount = cache.read("https://server-a.example|sid=2", "/files/roti.png")

        assertNotNull(hitA)
        assertTrue(hitA!!.isFresh(now))
        assertArrayEquals(bytesA, hitA.bytes)
        assertNotNull(hitB)
        assertArrayEquals(bytesB, hitB!!.bytes)
        assertNull(crossAccount)
    }

    @Test
    fun respectsCacheControlAndRejectsNonRasterTypes() {
        val now = 1_000_000L
        val cache = FileImageCache(tempFolder.newFolder("img-policy"), clock = { now })

        cache.write("scope", "/files/secret.png", "image/png", byteArrayOf(1, 2), "no-store", null, null)
        cache.write("scope", "/files/xss.svg", "image/svg+xml", "<svg/>".toByteArray(), "max-age=600", null, null)
        cache.write("scope", "/files/page.html", "text/html", "<html/>".toByteArray(), "max-age=600", null, null)

        assertNull(cache.read("scope", "/files/secret.png"))
        assertNull(cache.read("scope", "/files/xss.svg"))
        assertNull(cache.read("scope", "/files/page.html"))
    }

    @Test
    fun refreshesMetadataOn304AndEvictsOldestEntriesByLru() {
        var now = 1_000_000L
        val cache = FileImageCache(tempFolder.newFolder("img-lru"), maxTotalBytes = 10L, clock = { now })

        cache.write("scope", "/files/a.png", "image/png", ByteArray(6) { 1 }, "max-age=10", "\"ea\"", null)
        val staleAt = now + 20_000L
        val stale = cache.read("scope", "/files/a.png")!!
        assertFalse(stale.isFresh(staleAt))

        now = staleAt
        val refreshed = cache.refreshMetadata("scope", "/files/a.png", stale, "max-age=300", "\"ea-2\"", null)
        assertTrue(refreshed.isFresh(now + 1000L))
        assertEquals("\"ea-2\"", refreshed.etag)

        now += 5000L
        cache.write("scope", "/files/b.png", "image/png", ByteArray(6) { 2 }, "max-age=300", null, null)
        assertNull(cache.read("scope", "/files/a.png"))
        assertNotNull(cache.read("scope", "/files/b.png"))

        cache.clearAll()
        assertNull(cache.read("scope", "/files/b.png"))
    }
}
