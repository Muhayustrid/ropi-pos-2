package id.ropi.pos2

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.io.File
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Encrypted on-disk session jar backed by an AndroidKeyStore AES-256-GCM key.
 * Files hold IV + ciphertext + tag only, so backups or locked-device pulls
 * cannot expose session cookies.
 */
internal class SessionStore(context: Context) {
    private val dir = File(context.filesDir, "session").apply { mkdirs() }

    private fun file(name: String) = File(dir, name)

    fun read(name: String): ByteArray? = runCatching {
        val raw = file(name).takeIf { it.isFile }?.readBytes() ?: return null
        open(raw)
    }.getOrNull() ?: run {
        clear(name)
        null
    }

    fun write(name: String, plain: ByteArray) {
        val sealed = seal(plain)
        val target = file(name)
        val temp = File(dir, "$name.tmp")
        temp.writeBytes(sealed)
        if (!temp.renameTo(target)) {
            target.delete()
            check(temp.renameTo(target)) { "Gagal menyimpan sesi." }
        }
    }

    fun clear(name: String) {
        file(name).delete()
        File(dir, "$name.tmp").delete()
    }

    fun clearAll() {
        dir.listFiles()?.forEach { it.delete() }
        deleteSessionKey()
    }

    private fun seal(plain: ByteArray): ByteArray {
        val cipher = Cipher.getInstance(CIPHER)
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateSessionKey())
        val iv = cipher.iv
        require(iv.size == IV_BYTES) { "IV enkripsi sesi tidak valid." }
        return iv + cipher.doFinal(plain)
    }

    private fun open(sealed: ByteArray): ByteArray {
        require(sealed.size > IV_BYTES + TAG_BITS / 8) { "Berkas sesi terenkripsi rusak." }
        val cipher = Cipher.getInstance(CIPHER)
        cipher.init(
            Cipher.DECRYPT_MODE,
            getOrCreateSessionKey(),
            GCMParameterSpec(TAG_BITS, sealed.copyOfRange(0, IV_BYTES)),
        )
        return cipher.doFinal(sealed.copyOfRange(IV_BYTES, sealed.size))
    }

    private companion object {
        const val KEYSTORE_PROVIDER = "AndroidKeyStore"
        const val KEY_ALIAS = "ropi_pos2_session_key_v1"
        const val CIPHER = "AES/GCM/NoPadding"
        const val IV_BYTES = 12
        const val TAG_BITS = 128
        val keyLock = Any()

        fun getOrCreateSessionKey(): SecretKey = synchronized(keyLock) {
            val store = KeyStore.getInstance(KEYSTORE_PROVIDER).apply { load(null) }
            (store.getKey(KEY_ALIAS, null) as? SecretKey)?.let { return@synchronized it }
            KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE_PROVIDER).run {
                init(
                    KeyGenParameterSpec.Builder(
                        KEY_ALIAS,
                        KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
                    )
                        .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                        .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                        .setKeySize(256)
                        .setRandomizedEncryptionRequired(true)
                        .build(),
                )
                generateKey()
            }
        }

        fun deleteSessionKey() = synchronized(keyLock) {
            KeyStore.getInstance(KEYSTORE_PROVIDER).apply { load(null) }.deleteEntry(KEY_ALIAS)
        }
    }
}
