package id.ropi.pos2

import android.content.ClipData
import android.content.ClipboardManager
import android.net.ConnectivityManager
import android.net.Network
import android.net.Uri
import android.util.Base64
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import java.io.ByteArrayInputStream
import java.io.File
import java.io.InputStream
import java.net.HttpCookie
import java.net.HttpURLConnection
import java.net.URI
import java.util.concurrent.Executors
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.atomic.AtomicBoolean
import javax.net.ssl.HttpsURLConnection

internal const val DIAGNOSTIC_PATH = "/api/method/ropi_pos_2.api.diagnostics.submit_incidents"
internal const val AUTH_LOGIN_PATH = "/api/method/ropi_pos_2.api.auth.login"
internal const val AUTH_LOGOUT_PATH = "/api/method/ropi_pos_2.api.auth.logout"

internal fun canDispatchDiagnostic(expected: String?, current: String?, method: String, path: String): Boolean =
    !expected.isNullOrEmpty() && expected == current && method == "POST" && path == DIAGNOSTIC_PATH

internal const val APP_HOST = "ropi-pos-2.app"
// 10 MiB cap avoids WebView OOM spikes; APK/OTA binaries stream directly to disk via updateGet().
internal const val MAX_BYTES = 10 * 1024 * 1024
private val FILE_PATH =
    Regex("^/(?:private/)?files/(?:[A-Za-z0-9_.~()@:+,=-]|%[0-9A-Fa-f]{2})+(?:/(?:[A-Za-z0-9_.~()@:+,=-]|%[0-9A-Fa-f]{2})+)*$")

internal fun frappeUrl(origin: String, path: String): URI {
    val route = URI(path)
    require(!route.isAbsolute && route.rawAuthority == null && route.rawFragment == null)
    require(Regex("/api/(method|resource)/[A-Za-z0-9_./%-]+").matches(route.rawPath.orEmpty()))
    require(route.path.split('/').none { it == ".." || it == "." } && '\\' !in route.path)
    return URI(origin).resolve(route)
}

internal fun frappeFileUrl(origin: String, path: String): URI {
    val encoded = path.replace(" ", "%20")
    require(FILE_PATH.matches(encoded))
    require(encoded.split('/').none { it == ".." || it == "." })
    require(!encoded.contains("%2e", true) && !encoded.contains("%2f", true) && !encoded.contains("%5c", true))
    return URI(origin).resolve(encoded)
}

internal fun isUtf8TextContentType(contentType: String?): Boolean {
    val mime = contentType.orEmpty().substringBefore(';').trim().lowercase()
    return mime == "application/json" ||
        mime == "application/javascript" ||
        mime == "application/xml" ||
        mime.endsWith("+json") ||
        mime.startsWith("text/")
}

@CapacitorPlugin(name = "FrappeConnection")
class FrappeConnectionPlugin : Plugin() {
    private val disconnectExecutor = Executors.newCachedThreadPool()
    private val transport = NativeHttpTransport(
        adapter = AndroidHttpsExchangeAdapter(disconnectExecutor),
        cancelExecutor = disconnectExecutor,
    )
    private val sessionLock = Any()
    private var sessionGeneration = 0L
    private var networkCallback: ConnectivityManager.NetworkCallback? = null
    private val skipInitialNetworkAvailable = AtomicBoolean(true)

    private val cookies by lazy { cookieStore(context) }
    private val imageCache by lazy { FileImageCache(File(context.cacheDir, "pos2_image_cache")) }

    override fun load() {
        super.load()
        registerNetworkCallback()
    }

    private fun registerNetworkCallback() {
        runCatching {
            val manager = context.getSystemService(ConnectivityManager::class.java) ?: return
            val callback = object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: Network) {
                    if (skipInitialNetworkAvailable.getAndSet(false)) return
                    transport.markPoolStale("network-available")
                    notifyListeners("transportResume", JSObject().put("reason", "network-change"))
                }

                override fun onLost(network: Network) {
                    skipInitialNetworkAvailable.set(false)
                    transport.markPoolStale("network-lost")
                    notifyListeners("transportResume", JSObject().put("reason", "network-change"))
                }
            }
            manager.registerDefaultNetworkCallback(callback)
            networkCallback = callback
        }
    }

    internal fun onAppResumed(idleMs: Long) {
        if (idleMs >= RESUME_STALE_MS) {
            transport.markPoolStale("app-resume")
            notifyListeners(
                "transportResume",
                JSObject().put("reason", "app-resume").put("idleMs", idleMs),
            )
        }
    }

    private fun rejectTransport(call: PluginCall, error: TransportException) {
        val code = "${error.dispatch.wireValue}:${error.code.name}"
        val data = JSObject()
            .put("dispatch", error.dispatch.wireValue)
            .put("transportCode", error.code.name)
        call.reject(error.message ?: "Tidak dapat terhubung ke server ROPI POS 2.", code, null, data)
    }

    private fun cookieHeader(uri: URI): String =
        cookies.get(uri).joinToString("; ") { "${it.name}=${it.value}" }

    private fun storeResponseCookies(uri: URI, fields: Map<String?, List<String>>?, status: Int) {
        if (status !in 200..299) return
        fields?.entries
            ?.filter { it.key.equals("Set-Cookie", ignoreCase = true) }
            ?.forEach { entry ->
                entry.value.forEach { value ->
                    runCatching { HttpCookie.parse(value) }.getOrDefault(emptyList())
                        .forEach { cookies.add(uri, it) }
                }
            }
    }

    override fun shouldOverrideLoad(url: Uri): Boolean? =
        if (url.scheme == "https" && url.encodedAuthority == APP_HOST) null else true

    private fun cacheScopeFor(origin: String, uri: URI): String =
        "$origin|" + runCatching { cookieHeader(uri) }.getOrDefault("")

    @PluginMethod
    fun clearSession(call: PluginCall) {
        synchronized(sessionLock) {
            sessionGeneration++
            cookies.removeAll()
        }
        transport.markPoolStale("clear-session")
        imageCache.clearAll()
        call.resolve()
    }

    @PluginMethod
    fun cancelRequest(call: PluginCall) {
        val requestId = call.getString("requestId").orEmpty()
        val cancelled = if (requestId.isNotBlank()) transport.cancel(requestId) else false
        call.resolve(JSObject().put("cancelled", cancelled))
    }

    @PluginMethod
    fun resetConnections(call: PluginCall) {
        call.resolve(JSObject().put("epoch", transport.markPoolStale("js-reset")))
    }

    @PluginMethod
    fun request(call: PluginCall) {
        val rawPath = call.getString("path").orEmpty()
        val rawMethod = call.getString("method").orEmpty()
        val requestId = call.getString("requestId")
        val lane = selectTransportLane(rawPath, rawMethod, DIAGNOSTIC_PATH)
        val diagnostic = lane == TransportLane.DIAGNOSTIC
        val expectedOrigin = call.getString("diagnosticOrigin")
        val (requestGeneration, requestOrigin) = synchronized(sessionLock) {
            sessionGeneration to savedOrigin(context)
        }
        transport.submit(
            lane = lane,
            requestId = requestId,
            task = { handle ->
                try {
                    val origin = requestOrigin ?: throw TransportException(
                        message = "Masukkan URL server ROPI POS 2.",
                        dispatch = TransportDispatchPhase.NOT_DISPATCHED,
                        code = TransportErrorCode.ORIGIN_MISSING,
                    )
                    val path = rawPath
                    val method = rawMethod
                    if (diagnostic) {
                        if (!canDispatchDiagnostic(expectedOrigin, origin, method, path) ||
                            (call.getString("body")?.length ?: 0) > 22_000
                        ) {
                            throw TransportException(
                                message = "Permintaan diagnostik tidak valid.",
                                dispatch = TransportDispatchPhase.NOT_DISPATCHED,
                                code = TransportErrorCode.INVALID_REQUEST,
                            )
                        }
                    }
                    if (method !in setOf("GET", "POST", "PUT", "PATCH", "DELETE")) {
                        throw TransportException(
                            message = "Metode HTTP tidak valid.",
                            dispatch = TransportDispatchPhase.NOT_DISPATCHED,
                            code = TransportErrorCode.INVALID_REQUEST,
                        )
                    }
                    val fileRequest = lane == TransportLane.FILE
                    val uri = try {
                        if (fileRequest) frappeFileUrl(origin, path) else frappeUrl(origin, path)
                    } catch (error: Exception) {
                        throw TransportException(
                            message = error.localizedMessage ?: "Alamat permintaan tidak valid.",
                            dispatch = TransportDispatchPhase.NOT_DISPATCHED,
                            code = TransportErrorCode.INVALID_REQUEST,
                            cause = error,
                        )
                    }
                    val cacheScope = if (fileRequest) cacheScopeFor(origin, uri) else ""
                    val cachedEntry = if (fileRequest) imageCache.read(cacheScope, uri.rawPath.orEmpty()) else null
                    val now = System.currentTimeMillis()
                    if (cachedEntry != null && cachedEntry.isFresh(now)) {
                        call.resolve(
                            JSObject().put("status", 200)
                                .put("contentType", cachedEntry.contentType)
                                .put("body", Base64.encodeToString(cachedEntry.bytes, Base64.NO_WRAP)),
                        )
                        return@submit
                    }
                    val encodedBody = call.getString("body")
                    val bodyBytes = encodedBody?.let { encoded ->
                        if (method == "GET" || encoded.length > ((MAX_BYTES + 2) / 3) * 4) {
                            throw TransportException(
                                message = "Isi permintaan tidak valid.",
                                dispatch = TransportDispatchPhase.NOT_DISPATCHED,
                                code = TransportErrorCode.INVALID_REQUEST,
                            )
                        }
                        val decoded = Base64.decode(encoded, Base64.DEFAULT)
                        if (decoded.size > MAX_BYTES) {
                            throw TransportException(
                                message = "Isi permintaan melebihi batas ukuran.",
                                dispatch = TransportDispatchPhase.NOT_DISPATCHED,
                                code = TransportErrorCode.INVALID_REQUEST,
                            )
                        }
                        decoded
                    }
                    val rawHeaders = call.getObject("headers") ?: JSObject()
                    val forwarded = RequestHeaders.forward(
                        rawHeaders.keys().asSequence().associateWith { name ->
                            rawHeaders.getString(name).orEmpty()
                        },
                    ).toMutableMap()
                    if (fileRequest && cachedEntry != null) {
                        cachedEntry.etag?.let { forwarded["if-none-match"] = it }
                        cachedEntry.lastModified?.let { forwarded["if-modified-since"] = it }
                    }
                    val connectTimeoutMs = if (diagnostic) 4000 else 8000
                    val readTimeoutMs =
                        if (diagnostic) 4000
                        else if (bodyBytes != null && bodyBytes.size > 1024 * 1024) 60000
                        else 25000
                    val response = transport.execute(
                        handle = handle,
                        uri = uri,
                        method = method,
                        headers = forwarded,
                        bodyBytes = bodyBytes,
                        connectTimeoutMs = connectTimeoutMs,
                        readTimeoutMs = readTimeoutMs,
                        maxResponseBytes = MAX_BYTES,
                        beforeConnect = {
                            synchronized(sessionLock) {
                                if (requestGeneration != sessionGeneration) {
                                    throw TransportException(
                                        message = "Sesi POS telah berubah.",
                                        dispatch = TransportDispatchPhase.NOT_DISPATCHED,
                                        code = TransportErrorCode.SESSION_CHANGED,
                                    )
                                }
                                if (diagnostic && savedOrigin(context) != origin) {
                                    throw TransportException(
                                        message = "Server POS telah berubah.",
                                        dispatch = TransportDispatchPhase.NOT_DISPATCHED,
                                        code = TransportErrorCode.SESSION_CHANGED,
                                    )
                                }
                                val dynamic = mutableMapOf<String, String>()
                                cookieHeader(uri).takeIf { it.isNotBlank() }?.let { dynamic["Cookie"] = it }
                                dynamic
                            }
                        },
                        handleStatusOnly = { status, fields ->
                            if (fileRequest && status == 304 && cachedEntry != null) {
                                val firstHeader = { name: String ->
                                    fields?.entries?.firstOrNull { it.key.equals(name, ignoreCase = true) }?.value?.firstOrNull()
                                }
                                val refreshed = imageCache.refreshMetadata(
                                    scopeKey = cacheScope,
                                    path = uri.rawPath.orEmpty(),
                                    existing = cachedEntry,
                                    cacheControl = firstHeader("Cache-Control"),
                                    etag = firstHeader("ETag"),
                                    lastModified = firstHeader("Last-Modified"),
                                )
                                call.resolve(
                                    JSObject().put("status", 200)
                                        .put("contentType", refreshed.contentType)
                                        .put("body", Base64.encodeToString(refreshed.bytes, Base64.NO_WRAP)),
                                )
                                true
                            } else {
                                false
                            }
                        },
                        onResponseHeaders = { status, fields ->
                            synchronized(sessionLock) {
                                if (requestGeneration == sessionGeneration) {
                                    storeResponseCookies(uri, fields, status)
                                    if (status in 200..299 && uri.path == AUTH_LOGIN_PATH) sessionGeneration++
                                    if (status in 200..299 && uri.path == AUTH_LOGOUT_PATH) {
                                        sessionGeneration++
                                        cookies.removeAll()
                                        imageCache.clearAll()
                                    }
                                }
                            }
                        },
                    )
                    if (response.shortCircuited) return@submit
                    val status = response.status
                    val bytes = response.body
                    val contentType = response.contentType ?: "application/octet-stream"
                    val firstHeader = { name: String ->
                        response.headerFields?.entries?.firstOrNull { it.key.equals(name, ignoreCase = true) }?.value?.firstOrNull()
                    }
                    if (fileRequest && status == 200) {
                        imageCache.write(
                            scopeKey = cacheScope,
                            path = uri.rawPath.orEmpty(),
                            contentType = contentType,
                            bytes = bytes,
                            cacheControl = firstHeader("Cache-Control"),
                            etag = firstHeader("ETag"),
                            lastModified = firstHeader("Last-Modified"),
                        )
                    }
                    if (!fileRequest && isUtf8TextContentType(contentType)) {
                        call.resolve(
                            JSObject().put("status", status)
                                .put("contentType", contentType)
                                .put("contentDisposition", response.contentDisposition)
                                .put("encoding", "utf8")
                                .put("body", String(bytes, Charsets.UTF_8)),
                        )
                    } else {
                        call.resolve(
                            JSObject().put("status", status)
                                .put("contentType", contentType)
                                .put("contentDisposition", response.contentDisposition)
                                .put("body", Base64.encodeToString(bytes, Base64.NO_WRAP)),
                        )
                    }
                } catch (error: TransportException) {
                    rejectTransport(call, error)
                } catch (error: Exception) {
                    call.reject(error.localizedMessage ?: "Tidak dapat terhubung ke server ROPI POS 2.")
                }
            },
            onRejected = { _: RejectedExecutionException ->
                call.reject("Diagnostic upload already running.")
            },
        )
    }

    @PluginMethod
    fun getOrigin(call: PluginCall) {
        call.resolve(JSObject().put("origin", savedOrigin(context).orEmpty()))
    }

    @PluginMethod
    fun readDiagnostics(call: PluginCall) {
        val origin = call.getString("origin") ?: return call.reject("Missing diagnostic site.")
        if (origin != savedOrigin(context)) return call.reject("Diagnostic site changed.")
        call.resolve(JSObject().put("events", CashierDiagnosticsStore(context).events(origin)))
    }

    @PluginMethod
    fun acknowledgeDiagnostics(call: PluginCall) {
        val origin = call.getString("origin") ?: return call.reject("Missing diagnostic site.")
        if (origin != savedOrigin(context)) return call.reject("Diagnostic site changed.")
        val ids = call.getArray("ids") ?: return call.reject("Missing incident IDs.")
        if (ids.length() > 25) return call.reject("Too many incident IDs.")
        CashierDiagnosticsStore(context).acknowledge(origin, (0 until ids.length()).map(ids::optString).toSet())
        call.resolve()
    }

    @PluginMethod
    fun copyDiagnostics(call: PluginCall) {
        val text = call.getString("text") ?: return call.reject("Missing diagnostics.")
        if (text.length > 100_000) return call.reject("Diagnostics are too large.")
        activity.runOnUiThread {
            try {
                context.getSystemService(ClipboardManager::class.java)
                    .setPrimaryClip(ClipData.newPlainText("ROPI POS 2 diagnostics", text))
                call.resolve()
            } catch (_: Exception) {
                call.reject("Unable to copy diagnostics.")
            }
        }
    }

    /** One fixed update GET on the saved origin and this plugin's session jar; the body is streamed, never buffered. */
    internal fun updateGet(path: String, limit: Long, onBody: (InputStream) -> Unit) {
        require(isUpdatePath(path) && limit in 1..MAX_APK_BYTES) { "Permintaan pembaruan tidak valid." }
        val origin = savedOrigin(context) ?: error("Masukkan URL server ROPI POS 2.")
        val uri = frappeUrl(origin, path)
        val rawConnection = uri.toURL().openConnection()
        require(BuildConfig.DEBUG || rawConnection is HttpsURLConnection) { "Koneksi harus menggunakan HTTPS." }
        val connection = rawConnection as HttpURLConnection
        try {
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 8000
            connection.readTimeout = 60000
            connection.requestMethod = "GET"
            connection.setRequestProperty("cache-control", "no-store")
            cookieHeader(uri).takeIf { it.isNotBlank() }?.let { connection.setRequestProperty("Cookie", it) }
            requireUpdateStatus(connection.responseCode)
            require(connection.contentLengthLong <= limit) { "Berkas pembaruan terlalu besar." }
            connection.inputStream.use(onBody)
        } finally {
            connection.disconnect()
        }
    }

    /** Snapshot of the saved origin plus this jar's Cookie header; any change invalidates a checked update. */
    internal fun updateIdentity(): String {
        val origin = savedOrigin(context).orEmpty()
        if (origin.isEmpty()) return "|"
        return "$origin|" + runCatching {
            cookieHeader(URI(origin + UPDATE_LATEST_PATH))
        }.getOrDefault("")
    }

    @PluginMethod
    fun setOrigin(call: PluginCall) {
        val origin = ServerUrl.normalize(call.getString("origin").orEmpty(), BuildConfig.DEBUG)
        if (origin == null) {
            val message = if (BuildConfig.DEBUG) {
                "Masukkan alamat HTTP atau HTTPS yang valid."
            } else {
                "Masukkan alamat HTTPS yang valid."
            }
            call.reject(message)
            return
        }
        transport.executorFor(TransportLane.API).execute {
            if (!pingOrigin(origin)) {
                call.reject("Server ROPI POS 2 tidak merespons. Periksa alamat, sertifikat HTTPS, dan jaringan, lalu coba lagi.")
                return@execute
            }
            val changed = synchronized(sessionLock) {
                val previous = savedOrigin(context)
                saveOrigin(context, origin)
                if (previous != origin) {
                    sessionGeneration++
                    transport.markPoolStale("origin-change")
                    cookies.clearEverything()
                    imageCache.clearAll()
                }
                previous != origin
            }
            bridge.executeOnMainThread {
                if (changed) (activity as? MainActivity)?.updateDiagnosticOrigin(bridge.webView)
                call.resolve(JSObject().put("origin", origin))
            }
        }
    }

    private fun emptyMediaResponse(status: Int): WebResourceResponse {
        val safeStatus = status.coerceIn(400, 599)
        return WebResourceResponse(
            "text/plain",
            "utf-8",
            safeStatus,
            MediaProxyPolicy.reasonPhraseFor(safeStatus),
            MediaProxyPolicy.securityHeaders(),
            ByteArrayInputStream(ByteArray(0)),
        )
    }

    /**
     * Intercepts subresource `GET https://ropi-pos-2.app/(private/)?files/...`
     * requests from `<img>` / `<video>` elements and proxies them directly to the
     * configured server origin using the native encrypted cookie jar.
     */
    internal fun interceptMediaRequest(request: WebResourceRequest): WebResourceResponse? {
        val url = request.url ?: return null
        val encodedPath = url.encodedPath
        if (!MediaProxyPolicy.isInterceptableMediaRequest(
                isForMainFrame = request.isForMainFrame,
                method = request.method,
                scheme = url.scheme,
                authority = url.encodedAuthority,
                encodedPath = encodedPath,
            )
        ) {
            return null
        }

        val (requestGeneration, origin) = synchronized(sessionLock) {
            sessionGeneration to savedOrigin(context)
        }
        if (origin.isNullOrBlank()) return emptyMediaResponse(401)
        val uri = runCatching { frappeFileUrl(origin, encodedPath.orEmpty()) }.getOrNull()
            ?: return emptyMediaResponse(400)

        val requestHeaders = request.requestHeaders
        val rangeHeader = MediaProxyPolicy.headerCaseInsensitive(requestHeaders, "Range")
        val cacheScope = cacheScopeFor(origin, uri)
        val cachedEntry = if (rangeHeader == null) imageCache.read(cacheScope, uri.rawPath.orEmpty()) else null
        val now = System.currentTimeMillis()
        if (cachedEntry != null && cachedEntry.isFresh(now)) {
            val headers = MediaProxyPolicy.securityHeaders()
            headers["Content-Length"] = cachedEntry.bytes.size.toString()
            headers["Cache-Control"] = "private, max-age=60"
            return WebResourceResponse(
                cachedEntry.contentType,
                null,
                200,
                "OK",
                headers,
                ByteArrayInputStream(cachedEntry.bytes),
            )
        }

        var connection: HttpURLConnection? = null
        var transferOwnership = false
        try {
            val rawConn = uri.toURL().openConnection()
            if (!BuildConfig.DEBUG && rawConn !is HttpsURLConnection) return emptyMediaResponse(403)
            val conn = rawConn as HttpURLConnection
            connection = conn
            conn.instanceFollowRedirects = false
            conn.connectTimeout = 10000
            conn.readTimeout = 30000
            conn.requestMethod = "GET"

            for ((name, value) in MediaProxyPolicy.forwardRequestHeaders(requestHeaders)) {
                conn.setRequestProperty(name, value)
            }
            if (rangeHeader == null && cachedEntry != null) {
                cachedEntry.etag?.let { conn.setRequestProperty("if-none-match", it) }
                cachedEntry.lastModified?.let { conn.setRequestProperty("if-modified-since", it) }
            }
            synchronized(sessionLock) {
                if (requestGeneration != sessionGeneration) return emptyMediaResponse(401)
                cookieHeader(uri).takeIf { it.isNotBlank() }?.let { conn.setRequestProperty("Cookie", it) }
            }

            val status = conn.responseCode
            if (status == 304 && cachedEntry != null && rangeHeader == null) {
                val refreshed = imageCache.refreshMetadata(
                    scopeKey = cacheScope,
                    path = uri.rawPath.orEmpty(),
                    existing = cachedEntry,
                    cacheControl = conn.getHeaderField("Cache-Control"),
                    etag = conn.getHeaderField("ETag"),
                    lastModified = conn.getHeaderField("Last-Modified"),
                )
                val headers = MediaProxyPolicy.securityHeaders()
                headers["Content-Length"] = refreshed.bytes.size.toString()
                return WebResourceResponse(
                    refreshed.contentType,
                    null,
                    200,
                    "OK",
                    headers,
                    ByteArrayInputStream(refreshed.bytes),
                )
            }
            if (status !in setOf(200, 206)) {
                val mapped = if (status in 300..399) 403 else status
                return emptyMediaResponse(mapped)
            }

            val safeMime = MediaProxyPolicy.resolveSafeMediaMimeType(conn.contentType, uri.rawPath.orEmpty())
                ?: return emptyMediaResponse(415)

            val responseHeaders = MediaProxyPolicy.securityHeaders()
            responseHeaders["Content-Type"] = safeMime
            conn.getHeaderField("Content-Range")?.takeIf { it.isNotBlank() }?.let { responseHeaders["Content-Range"] = it }
            conn.getHeaderField("Accept-Ranges")?.takeIf { it.isNotBlank() }?.let { responseHeaders["Accept-Ranges"] = it }
            conn.getHeaderField("ETag")?.takeIf { it.isNotBlank() }?.let { responseHeaders["ETag"] = it }
            conn.getHeaderField("Last-Modified")?.takeIf { it.isNotBlank() }?.let { responseHeaders["Last-Modified"] = it }
            conn.getHeaderField("Cache-Control")?.takeIf { it.isNotBlank() }?.let { responseHeaders["Cache-Control"] = it }

            val contentLength = conn.contentLengthLong
            if (contentLength >= 0L) {
                responseHeaders["Content-Length"] = contentLength.toString()
            }

            if (
                status == 200 &&
                rangeHeader == null &&
                ImageCachePolicy.isCacheableContentType(safeMime) &&
                contentLength in 1L..ImageCachePolicy.MAX_ENTRY_BYTES.toLong()
            ) {
                val bytes = conn.inputStream.use { it.readBytes() }
                responseHeaders["Content-Length"] = bytes.size.toString()
                imageCache.write(
                    scopeKey = cacheScope,
                    path = uri.rawPath.orEmpty(),
                    contentType = safeMime,
                    bytes = bytes,
                    cacheControl = conn.getHeaderField("Cache-Control"),
                    etag = conn.getHeaderField("ETag"),
                    lastModified = conn.getHeaderField("Last-Modified"),
                )
                return WebResourceResponse(
                    safeMime,
                    null,
                    200,
                    "OK",
                    responseHeaders,
                    ByteArrayInputStream(bytes),
                )
            }

            val stream = DisconnectingInputStream(conn.inputStream, conn)
            transferOwnership = true
            return WebResourceResponse(
                safeMime,
                null,
                status,
                MediaProxyPolicy.reasonPhraseFor(status),
                responseHeaders,
                stream,
            )
        } catch (_: Exception) {
            return emptyMediaResponse(502)
        } finally {
            if (!transferOwnership) {
                connection?.disconnect()
            }
        }
    }

    override fun handleOnDestroy() {
        networkCallback?.let { cb ->
            runCatching {
                context.getSystemService(ConnectivityManager::class.java)?.unregisterNetworkCallback(cb)
            }
        }
        networkCallback = null
        transport.shutdown()
        super.handleOnDestroy()
    }

    private companion object {
        const val RESUME_STALE_MS = 5_000L
    }
}
