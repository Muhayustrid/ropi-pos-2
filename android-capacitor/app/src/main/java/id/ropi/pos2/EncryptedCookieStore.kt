package id.ropi.pos2

import java.net.CookieStore
import java.net.HttpCookie
import java.net.URI

/** Where sealed blobs live; the Android implementation is Keystore-backed. */
internal interface SecretBox {
    fun read(name: String): ByteArray?
    fun write(name: String, plain: ByteArray)
    fun clear(name: String)
    fun clearAll()
}

/**
 * Persistent encrypted cookie jar guarded by one lock so API and file pools
 * cannot interleave a stale Set-Cookie over a newer jar.
 */
internal class EncryptedCookieStore(
    private val box: SecretBox,
    private val name: String = "cookies",
) : CookieStore {
    private val lock = Any()
    private val cookies = mutableListOf<HttpCookie>()

    init {
        box.read(name)?.let { sealed ->
            cookies.addAll(runCatching { CookieCodec.decode(sealed) }.getOrDefault(emptyList()))
            prune()
        }
    }

    override fun add(uri: URI, cookie: HttpCookie) {
        synchronized(lock) {
            if (cookie.domain.isNullOrBlank()) cookie.domain = uri.host
            if (cookie.path.isNullOrBlank()) cookie.path = defaultPath(uri.path)
            cookie.version = 0
            cookies.removeAll { it.name == cookie.name && it.domain.equals(cookie.domain, true) && it.path == cookie.path }
            cookies.add(cookie)
            persist()
        }
    }

    override fun get(uri: URI): MutableList<HttpCookie> =
        synchronized(lock) {
            prune()
            cookiesFor(cookies, uri).toMutableList()
        }

    override fun getCookies(): MutableList<HttpCookie> = synchronized(lock) {
        prune()
        cookies.toMutableList()
    }

    override fun getURIs(): MutableList<URI> = mutableListOf()

    override fun remove(uri: URI, cookie: HttpCookie): Boolean = synchronized(lock) {
        val removed = cookies.removeAll {
            it.name == cookie.name && it.domain.equals(cookie.domain, true) && it.path == cookie.path
        }
        if (removed) persist()
        removed
    }

    override fun removeAll(): Boolean = synchronized(lock) {
        val had = cookies.isNotEmpty()
        cookies.clear()
        box.clear(name)
        had
    }

    /** Explicit wipe used by logout/origin change: cookies and their key. */
    fun clearEverything() {
        synchronized(lock) {
            cookies.clear()
            box.clearAll()
        }
    }

    private fun prune() {
        if (cookies.removeAll { it.hasExpired() }) persist()
    }

    private fun persist() {
        box.write(name, CookieCodec.encode(cookies))
    }

    private fun defaultPath(path: String?): String {
        val value = path.orEmpty()
        if (!value.startsWith("/")) return "/"
        val last = value.lastIndexOf('/')
        return if (last <= 0) "/" else value.substring(0, last)
    }
}
