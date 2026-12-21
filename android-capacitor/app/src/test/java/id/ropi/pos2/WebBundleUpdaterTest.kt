package id.ropi.pos2

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.io.FileOutputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

class WebBundleUpdaterTest {
    @get:Rule
    val temp = TemporaryFolder()

    private class MemoryKv : OtaKeyValue {
        private val map = mutableMapOf<String, Any>()
        override fun getString(key: String): String? = map[key] as? String
        override fun getLong(key: String, default: Long): Long = map[key] as? Long ?: default
        override fun getInt(key: String, default: Int): Int = map[key] as? Int ?: default
        override fun putString(key: String, value: String?) {
            if (value == null) map.remove(key) else map[key] = value
        }
        override fun putLong(key: String, value: Long) { map[key] = value }
        override fun putInt(key: String, value: Int) { map[key] = value }
        override fun clear() { map.clear() }
    }

    private fun writeZip(entries: Map<String, ByteArray>): File {
        val file = temp.newFile("bundle-${System.nanoTime()}.zip")
        ZipOutputStream(FileOutputStream(file)).use { zos ->
            for ((name, bytes) in entries) {
                zos.putNextEntry(ZipEntry(name))
                zos.write(bytes)
                zos.closeEntry()
            }
        }
        return file
    }

    private fun writeBootableBundle(dir: File) {
        File(dir, "assets").mkdirs()
        File(dir, "assets/index.js").writeText("console.log('ROPI POS 2')")
        File(dir, "index.html").writeText("""<script type="module" src="/assets/index.js"></script>""")
    }

    @Test
    fun otaPathsAreAllowlistedAndStrict() {
        assertEquals("/api/method/ropi_pos_2.api.updates.check_ota_update", otaPath())
        assertEquals(
            "/api/method/ropi_pos_2.api.updates.download_ota_bundle?bundle_id=0123456789abcdef",
            otaPath("0123456789abcdef"),
        )
        assertTrue(isUpdatePath(otaPath()))
        assertTrue(isUpdatePath(otaPath("0123456789abcdef")))
        assertFalse(isUpdatePath("/api/method/ropi_pos_2.api.updates.download_ota_bundle?bundle_id=short"))
        assertFalse(isUpdatePath("/api/method/ropi_pos_2.api.updates.download_ota_bundle?bundle_id=../../etc/passwd"))
    }

    @Test
    fun parseOtaLatestParsesMinApkVersionCodeAndRejectsLegacyField() {
        assertNull(parseOtaLatest("""{"message":null}"""))
        val sha = "a".repeat(64)
        val hash = "b".repeat(64)
        val json = """
            {"message":{
                "bundle_id":"0123456789abcdef",
                "content_hash":"$hash",
                "version_name":"1.0.0",
                "min_apk_version_code":2,
                "size_bytes":1024,
                "sha256":"$sha"
            }}
        """.trimIndent()
        val parsed = parseOtaLatest(json)
        assertNotNull(parsed)
        assertEquals("0123456789abcdef", parsed!!.bundleId)
        assertEquals(hash, parsed.contentHash)
        assertEquals(2L, parsed.minApkVersionCode)
        assertEquals(hash, parseOtaContentHash("""{"content_hash":"${hash.uppercase()}"}"""))
        assertNull(parseOtaContentHash("""{"content_hash":"short"}"""))

        val legacyFieldJson = json.replace("min_apk_version_code", "min_native_version_code")
        assertTrue(runCatching { parseOtaLatest(legacyFieldJson) }.isFailure)
    }

    @Test
    fun extractZipSafelyExtractsValidArchiveAndRejectsTraversal() {
        val okZip = writeZip(
            mapOf(
                "index.html" to "<html>ok</html>".toByteArray(),
                "assets/app.js" to "console.log(1)".toByteArray(),
            ),
        )
        val dest = File(temp.root, "extracted-ok")
        extractZipSafely(okZip, dest)
        assertTrue(File(dest, "index.html").isFile)
        assertTrue(File(dest, "assets/app.js").isFile)

        val evilZip = writeZip(
            mapOf(
                "../evil.txt" to "pwn".toByteArray(),
                "index.html" to "<html>ok</html>".toByteArray(),
            ),
        )
        assertTrue(runCatching { extractZipSafely(evilZip, File(temp.root, "extracted-evil")) }.isFailure)

        val backslashZip = writeZip(
            mapOf(
                "assets\\..\\evil.txt" to "pwn".toByteArray(),
                "index.html" to "<html>ok</html>".toByteArray(),
            ),
        )
        assertTrue(runCatching { extractZipSafely(backslashZip, File(temp.root, "extracted-bs")) }.isFailure)
    }

    @Test
    fun bootRejectsPendingAndActiveBundlesWhoseEntryScriptIsMissing() {
        for (state in listOf("pending", "active")) {
            val kv = MemoryKv()
            val store = WebBundleStore(temp.newFolder(state), kv)
            val id = "1111111111111111"
            val dir = store.bundleDir(id).apply { mkdirs() }
            File(dir, "index.html").writeText(
                """<div id="app"></div><script type="module" crossorigin src="/assets/index.js"></script>""",
            )
            kv.putLong("apk_version_code", 1L)
            kv.putString("${state}_bundle_id", id)
            if (state == "pending") assertTrue(store.authorizePendingBoot(id))

            assertNull("$state bundle must fall back on its first boot", store.resolveBootDirectory(1L))
            assertEquals(id, store.failedBundleId())
            assertNull(store.activeBundleId())
            assertNull(store.pendingBundleId())
        }
    }

    @Test
    fun downloadedBundleDoesNotBootUntilAuthorized() {
        val store = WebBundleStore(temp.newFolder("downloaded"), MemoryKv())
        val bundleId = "1111111111111111"
        val dir = store.bundleDir(bundleId).apply { mkdirs() }
        writeBootableBundle(dir)
        store.stagePending(1L, bundleId, "a".repeat(64))

        repeat(3) { assertNull(store.resolveBootDirectory(1L)) }
        assertEquals(bundleId, store.pendingBundleId())
        assertNull(store.failedBundleId())
    }

    @Test
    fun storePromotesPendingAndAutoRollsBackAfterFailedBoots() {
        val root = File(temp.root, "ota_bundles")
        val kv = MemoryKv()
        val store = WebBundleStore(root, kv)

        assertNull(store.resolveBootDirectory(1L))

        val bundleA = "1111111111111111"
        val dirA = store.bundleDir(bundleA).apply { mkdirs() }
        writeBootableBundle(dirA)
        store.stagePending(1L, bundleA, "a".repeat(64))
        assertTrue(store.authorizePendingBoot(bundleA))

        assertEquals(dirA, store.resolveBootDirectory(1L))
        assertEquals(bundleA, store.markReady(dirA))
        assertEquals(bundleA, store.activeBundleId())
        assertNull(store.pendingBundleId())

        val bundleB = "2222222222222222"
        val dirB = store.bundleDir(bundleB).apply { mkdirs() }
        writeBootableBundle(dirB)
        store.stagePending(1L, bundleB, "b".repeat(64))
        assertFalse(store.authorizePendingBoot(bundleA))
        assertEquals(dirA, store.resolveBootDirectory(1L))
        assertEquals(bundleA, store.markReady(dirA))
        assertEquals(bundleB, store.pendingBundleId())
        assertTrue(store.authorizePendingBoot(bundleB))

        assertEquals(dirB, store.resolveBootDirectory(1L))
        assertEquals(dirB, store.resolveBootDirectory(1L))
        assertEquals(dirA, store.resolveBootDirectory(1L))
        assertEquals(bundleB, store.failedBundleId())
        assertFalse(dirB.exists())

        assertNull(store.resolveBootDirectory(2L))
        assertNull(store.activeBundleId())
        assertFalse(dirA.exists())
    }

    @Test
    fun effectiveContentHashMatchesExactDirectoryNameOnly() {
        val store = WebBundleStore(temp.newFolder("hash-check"), MemoryKv())
        val bundleId = "1111111111111111"
        val bundleHash = "c".repeat(64)
        val builtInHash = "d".repeat(64)
        store.stagePending(1L, bundleId, bundleHash)

        assertEquals(bundleHash, store.effectiveContentHash("/data/user/0/id.ropi.pos2/files/ota_bundles/$bundleId", builtInHash))
        assertEquals(builtInHash, store.effectiveContentHash("/tmp/prefix$bundleId", builtInHash))
        assertEquals(builtInHash, store.effectiveContentHash("", builtInHash))
    }
}
