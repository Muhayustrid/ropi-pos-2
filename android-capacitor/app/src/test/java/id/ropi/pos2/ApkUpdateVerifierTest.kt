package id.ropi.pos2

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.security.MessageDigest

class ApkUpdateVerifierTest {
    private val digest = "ab".repeat(32)

    private fun releaseJson(
        sizeBytes: String = "1234",
        notes: String = "\"Perbaikan cetak\"",
        publishedAt: String = "\"2026-12-21 12:00:00\"",
        extra: String = "",
    ) = """{"name":"APK-0001","version_name":"1.0.1","version_code":2,"size_bytes":$sizeBytes,"sha256":"$digest","min_ota_compatible":0,"release_notes":$notes,"published_at":$publishedAt$extra}"""

    private fun checkEnvelope(
        minSupported: String = "1",
        forceUpdate: String = "false",
        release: String = releaseJson(),
        extra: String = "",
    ) = """{"message":{"min_supported_apk_version_code":$minSupported,"force_update":$forceUpdate,"release":$release$extra}}"""

    @Test fun acceptsRopiPos2CheckEnvelopeAndMapsReleaseNotes() {
        val maxSizeResult = parseApkCheck(checkEnvelope(release = releaseJson(sizeBytes = (32L * 1024 * 1024).toString())))
        assertEquals(1L, maxSizeResult.minSupportedApkVersionCode)
        assertFalse(maxSizeResult.forceUpdate)
        assertEquals(
            UpdateMetadata(
                versionName = "1.0.1",
                versionCode = 2L,
                sizeBytes = 32L * 1024 * 1024,
                sha256 = digest,
                notes = "Perbaikan cetak",
                name = "APK-0001",
                minOtaCompatible = 0L,
                publishedAt = "2026-12-21 12:00:00",
            ),
            maxSizeResult.release,
        )
        val nullableResult = parseApkCheck(
            checkEnvelope(
                minSupported = "3",
                forceUpdate = "true",
                release = releaseJson(notes = "null", publishedAt = "null"),
            ),
        )
        assertEquals(3L, nullableResult.minSupportedApkVersionCode)
        assertTrue(nullableResult.forceUpdate)
        assertEquals("", nullableResult.release?.notes)
        assertNull(nullableResult.release?.publishedAt)
    }

    @Test fun acceptsNullReleaseWhenNonePublished() {
        val result = parseApkCheck(checkEnvelope(minSupported = "2", forceUpdate = "true", release = "null"))
        assertEquals(2L, result.minSupportedApkVersionCode)
        assertTrue(result.forceUpdate)
        assertNull(result.release)
    }

    @Test fun rejectsMalformedOrOversizedMetadata() {
        val bad = listOf(
            "",
            "[]",
            "{}",
            """{"message":null}""",
            """{"message":null,"extra":1}""",
            checkEnvelope(minSupported = "0"),
            checkEnvelope(forceUpdate = "\"false\""),
            checkEnvelope(extra = ""","extra":1"""),
            checkEnvelope(release = releaseJson(sizeBytes = (32L * 1024 * 1024 + 1).toString())),
            checkEnvelope(release = releaseJson(sizeBytes = "0")),
            checkEnvelope(release = releaseJson(sizeBytes = "1.5")),
            checkEnvelope(release = releaseJson(notes = "7")),
            checkEnvelope(release = releaseJson(extra = ""","extra":1""")),
            """{"message":{"min_supported_apk_version_code":1,"force_update":false,"release":{"version_name":"1.0.1","version_code":2,"size_bytes":1234,"sha256":"$digest","notes":"old"}}}""",
            """{"message":{"min_supported_apk_version_code":1,"force_update":false,"release":{"name":"APK-1","version_name":"","version_code":2,"size_bytes":1234,"sha256":"$digest","min_ota_compatible":0,"release_notes":"","published_at":null}}}""",
            """{"message":{"min_supported_apk_version_code":1,"force_update":false,"release":{"name":"APK-1","version_name":"1.0.1","version_code":2,"size_bytes":1234,"sha256":"${"zz".repeat(32)}","min_ota_compatible":0,"release_notes":"","published_at":null}}}""",
            checkEnvelope() + " trailing",
            """{"message":{"min_supported_apk_version_code":1,"force_update":false,"force_update":true,"release":null}}""",
        )
        for (json in bad) {
            assertTrue(json, runCatching { parseApkCheck(json) }.isFailure)
        }
    }

    @Test fun onlyHigherVersionCodeIsAnUpdate() {
        val meta = parseApkCheck(checkEnvelope()).release!!
        assertTrue(isNewer(meta, 1))
        assertFalse(isNewer(meta, 2))
        assertFalse(isNewer(meta, 3))
    }

    @Test fun allowlistsOnlyRopiPos2UpdateEndpoints() {
        assertEquals(
            "/api/method/ropi_pos_2.api.updates.check_apk_update?current_version_code=1",
            updateCheckPath(1),
        )
        assertEquals(
            "/api/method/ropi_pos_2.api.updates.download_apk?version_code=6",
            updateDownloadPath(6),
        )
        for (code in listOf(0L, -1L, 2147483648L)) {
            assertTrue("$code", runCatching { updateCheckPath(code) }.isFailure)
            assertTrue("$code", runCatching { updateDownloadPath(code) }.isFailure)
        }
        assertTrue(isUpdatePath(UPDATE_LATEST_PATH))
        assertTrue(isUpdatePath(updateCheckPath(1)))
        assertTrue(isUpdatePath(updateDownloadPath(6)))
        for (path in listOf(
            "/api/method/other.latest",
            "/api/method/ropi_pos_2.api.updates.check_apk_update?current_version_code=0",
            "/api/method/ropi_pos_2.api.updates.check_apk_update?x=1",
            "/api/method/ropi_pos_2.api.updates.download_apk",
            "/api/method/ropi_pos_2.api.updates.download_apk?version_code=6&x=1",
            "/api/method/ropi_pos_2.api.updates.download_apk?version_code=0",
            "https://evil.example/api/method/ropi_pos_2.api.updates.check_apk_update",
        )) {
            assertFalse(path, isUpdatePath(path))
        }
    }

    @Test fun rejectsRedirectsAndNonSuccess() {
        requireUpdateStatus(200)
        for (status in listOf(204, 301, 302, 307, 400, 401, 404, 500)) {
            assertTrue("$status", runCatching { requireUpdateStatus(status) }.isFailure)
        }
    }

    @Test fun verifiesExactSizeAndDigest() {
        val bytes = ByteArray(5000) { (it % 251).toByte() }
        val sha = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        val output = ByteArrayOutputStream()
        assertEquals(bytes.size.toLong(), copyVerified(ByteArrayInputStream(bytes), output, bytes.size.toLong(), sha))
        assertArrayEquals(bytes, output.toByteArray())

        assertTrue(runCatching { copyVerified(ByteArrayInputStream(bytes), ByteArrayOutputStream(), 4999, sha) }.isFailure)
        assertTrue(runCatching { copyVerified(ByteArrayInputStream(bytes), ByteArrayOutputStream(), 5001, sha) }.isFailure)
        assertTrue(runCatching { copyVerified(ByteArrayInputStream(bytes), ByteArrayOutputStream(), bytes.size.toLong(), "00".repeat(32)) }.isFailure)
        assertTrue(runCatching { copyVerified(ByteArrayInputStream(ByteArray(1)), ByteArrayOutputStream(), 1, sha, limit = 0) }.isFailure)
    }

    @Test fun requiresSameNonEmptySignerSet() {
        val signer = "aa".repeat(32)
        assertTrue(signersMatch(setOf(signer), setOf(signer)))
        assertFalse(signersMatch(setOf(signer), setOf("bb".repeat(32))))
        assertFalse(signersMatch(setOf(signer), emptySet()))
        assertFalse(signersMatch(emptySet(), emptySet()))
        assertFalse(signersMatch(emptySet(), setOf(signer)))
    }

    @Test fun grantsApkOnlyToPermittedInstaller() {
        assertEquals(
            "com.android.packageinstaller",
            trustedInstallerPackage(listOf("evil.app", "com.android.packageinstaller")) {
                it == "com.android.packageinstaller"
            },
        )
        assertNull(trustedInstallerPackage(listOf("evil.app")) { false })
        assertNull(trustedInstallerPackage(emptyList()) { true })
    }
}
