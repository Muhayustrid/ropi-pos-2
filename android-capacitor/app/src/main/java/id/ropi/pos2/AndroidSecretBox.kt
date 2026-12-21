package id.ropi.pos2

import android.content.Context

/** Android-backed SecretBox: AndroidKeyStore AES key plus app-private files. */
internal class AndroidSecretBox(context: Context) : SecretBox {
    private val store = SessionStore(context)
    override fun read(name: String): ByteArray? = store.read(name)
    override fun write(name: String, plain: ByteArray) = store.write(name, plain)
    override fun clear(name: String) = store.clear(name)
    override fun clearAll() = store.clearAll()
}

internal fun cookieStore(context: Context): EncryptedCookieStore =
    EncryptedCookieStore(AndroidSecretBox(context.applicationContext))
