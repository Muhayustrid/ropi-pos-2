package id.ropi.pos2

import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.BindException
import java.net.ConnectException
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.NoRouteToHostException
import java.net.PortUnreachableException
import java.net.Socket
import java.net.SocketTimeoutException
import java.net.URI
import java.net.UnknownHostException
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.Future
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.SynchronousQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.atomic.AtomicReference
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLException
import javax.net.ssl.SSLSocketFactory

internal const val FIXED_LENGTH_STREAMING_THRESHOLD_BYTES = 1024 * 1024
internal const val DEFAULT_IDLE_EVICT_MS = 45_000L

internal enum class TransportDispatchPhase(val wireValue: String) {
    NOT_DISPATCHED("not-dispatched"),
    POSSIBLY_DISPATCHED("possibly-dispatched"),
}

internal enum class TransportErrorCode {
    CANCELLED,
    SESSION_CHANGED,
    ORIGIN_MISSING,
    INVALID_REQUEST,
    CONNECT_FAILED,
    TLS_FAILED,
    TIMEOUT_CONNECT,
    TIMEOUT_READ,
    IO_AFTER_DISPATCH,
    REDIRECT_BLOCKED,
    RESPONSE_TOO_LARGE,
}

internal enum class TransportLane {
    CRITICAL,
    API,
    FILE,
    DIAGNOSTIC,
}

internal class TransportException(
    message: String,
    val dispatch: TransportDispatchPhase,
    val code: TransportErrorCode,
    cause: Throwable? = null,
) : Exception(message, cause)

internal fun isCriticalApiPath(rawPath: String): Boolean {
    val clean = rawPath.substringBefore('?')
    return clean == "/api/method/ropi_pos_2.api.cashier.submit_order" ||
        clean == "/api/method/ropi_pos_2.api.orders.void_order" ||
        clean == "/api/method/ropi_pos_2.api.orders.create_return" ||
        clean == "/api/method/ropi_pos_2.api.shifts.open_shift" ||
        clean == "/api/method/ropi_pos_2.api.shifts.close_shift" ||
        clean == "/api/method/ropi_pos_2.api.shifts.force_close_shift" ||
        clean == "/api/method/ropi_pos_2.api.auth.login" ||
        clean == "/api/method/ropi_pos_2.api.auth.logout" ||
        clean == "/api/method/ropi_pos_2.api.auth.get_context" ||
        clean == "/api/method/ping"
}

internal fun selectTransportLane(rawPath: String, rawMethod: String, diagnosticPath: String): TransportLane {
    if (rawPath.substringBefore('?') == diagnosticPath) return TransportLane.DIAGNOSTIC
    if (rawMethod == "GET" && (rawPath.startsWith("/files/") || rawPath.startsWith("/private/files/"))) {
        return TransportLane.FILE
    }
    return if (isCriticalApiPath(rawPath)) TransportLane.CRITICAL else TransportLane.API
}

internal fun shouldUseFixedLengthStreaming(bodySize: Int): Boolean =
    bodySize > FIXED_LENGTH_STREAMING_THRESHOLD_BYTES

/**
 * Wraps the platform [SSLSocketFactory] with a monotonically advancing [epoch]
 * so bumping the epoch after idle, resume, network change, or I/O failure gives
 * AOSP's HttpsURLConnection pool a distinct key and avoids reusing dead sockets.
 */
internal class EpochSSLSocketFactory(
    val epoch: Long,
    private val delegate: SSLSocketFactory,
) : SSLSocketFactory() {
    override fun getDefaultCipherSuites(): Array<String> = delegate.defaultCipherSuites

    override fun getSupportedCipherSuites(): Array<String> = delegate.supportedCipherSuites

    override fun createSocket(s: Socket?, host: String?, port: Int, autoClose: Boolean): Socket =
        delegate.createSocket(s, host, port, autoClose)

    override fun createSocket(host: String?, port: Int): Socket =
        delegate.createSocket(host, port)

    override fun createSocket(host: String?, port: Int, localHost: InetAddress?, localPort: Int): Socket =
        delegate.createSocket(host, port, localHost, localPort)

    override fun createSocket(host: InetAddress?, port: Int): Socket =
        delegate.createSocket(host, port)

    override fun createSocket(address: InetAddress?, port: Int, localAddress: InetAddress?, localPort: Int): Socket =
        delegate.createSocket(address, port, localAddress, localPort)

    override fun equals(other: Any?): Boolean =
        other is EpochSSLSocketFactory && other.epoch == epoch && other.delegate == delegate

    override fun hashCode(): Int = 31 * epoch.hashCode() + delegate.hashCode()
}

internal data class HttpExchangeRequest(
    val uri: URI,
    val method: String,
    val headers: Map<String, String>,
    val bodyBytes: ByteArray?,
    val connectTimeoutMs: Int,
    val readTimeoutMs: Int,
    val maxResponseBytes: Int,
    val connectionEpoch: Long,
    val isCancelled: () -> Boolean,
    val registerCancelHandle: (() -> Unit) -> Unit,
    val beforeConnect: () -> Map<String, String>,
    val onDispatched: () -> Unit,
    val handleStatusOnly: (status: Int, headers: Map<String?, List<String>>?) -> Boolean = { _, _ -> false },
    val onResponseHeaders: (status: Int, headers: Map<String?, List<String>>?) -> Unit = { _, _ -> },
)

internal data class HttpExchangeResponse(
    val status: Int,
    val contentType: String?,
    val contentDisposition: String?,
    val headerFields: Map<String?, List<String>>?,
    val body: ByteArray,
    val shortCircuited: Boolean = false,
)

internal interface HttpExchangeAdapter {
    fun execute(request: HttpExchangeRequest): HttpExchangeResponse
}

internal fun classifyPreConnectFailure(error: Throwable): TransportException =
    when (error) {
        is TransportException -> error
        is SocketTimeoutException -> TransportException(
            message = error.localizedMessage ?: "Waktu sambung ke server habis.",
            dispatch = TransportDispatchPhase.NOT_DISPATCHED,
            code = TransportErrorCode.TIMEOUT_CONNECT,
            cause = error,
        )
        is SSLException -> TransportException(
            message = error.localizedMessage ?: "Koneksi HTTPS ke server gagal.",
            dispatch = TransportDispatchPhase.NOT_DISPATCHED,
            code = TransportErrorCode.TLS_FAILED,
            cause = error,
        )
        is UnknownHostException,
        is ConnectException,
        is NoRouteToHostException,
        is BindException,
        is PortUnreachableException,
        is IOException,
        -> TransportException(
            message = error.localizedMessage ?: "Tidak dapat terhubung ke server ROPI POS 2.",
            dispatch = TransportDispatchPhase.NOT_DISPATCHED,
            code = TransportErrorCode.CONNECT_FAILED,
            cause = error,
        )
        else -> TransportException(
            message = error.localizedMessage ?: "Tidak dapat terhubung ke server ROPI POS 2.",
            dispatch = TransportDispatchPhase.NOT_DISPATCHED,
            code = TransportErrorCode.CONNECT_FAILED,
            cause = error,
        )
    }

internal fun classifyPostDispatchFailure(error: Throwable): TransportException =
    when (error) {
        is TransportException -> error
        is SocketTimeoutException -> TransportException(
            message = error.localizedMessage ?: "Respons server habis waktu.",
            dispatch = TransportDispatchPhase.POSSIBLY_DISPATCHED,
            code = TransportErrorCode.TIMEOUT_READ,
            cause = error,
        )
        else -> TransportException(
            message = error.localizedMessage ?: "Koneksi ke server terputus.",
            dispatch = TransportDispatchPhase.POSSIBLY_DISPATCHED,
            code = TransportErrorCode.IO_AFTER_DISPATCH,
            cause = error,
        )
    }

internal class AndroidHttpsExchangeAdapter(
    private val disconnectExecutor: ExecutorService,
    private val baseFactoryProvider: () -> SSLSocketFactory = { HttpsURLConnection.getDefaultSSLSocketFactory() },
) : HttpExchangeAdapter {
    private var cachedEpoch = -1L
    private var cachedFactory: SSLSocketFactory? = null

    private fun socketFactoryFor(epoch: Long): SSLSocketFactory = synchronized(this) {
        val current = cachedFactory
        if (current != null && cachedEpoch == epoch) return current
        val next = EpochSSLSocketFactory(epoch, baseFactoryProvider())
        cachedEpoch = epoch
        cachedFactory = next
        next
    }

    override fun execute(request: HttpExchangeRequest): HttpExchangeResponse {
        val rawConnection = request.uri.toURL().openConnection()
        if (!BuildConfig.DEBUG && rawConnection !is HttpsURLConnection) {
            throw TransportException(
                message = "Koneksi harus menggunakan HTTPS.",
                dispatch = TransportDispatchPhase.NOT_DISPATCHED,
                code = TransportErrorCode.TLS_FAILED,
            )
        }
        val connection = rawConnection as HttpURLConnection
        var dispatched = false
        try {
            request.registerCancelHandle {
                runCatching { disconnectExecutor.execute { runCatching { connection.disconnect() } } }
            }
            if (connection is HttpsURLConnection) {
                connection.sslSocketFactory = socketFactoryFor(request.connectionEpoch)
            }
            connection.instanceFollowRedirects = false
            connection.connectTimeout = request.connectTimeoutMs
            connection.readTimeout = request.readTimeoutMs
            connection.requestMethod = request.method
            for ((name, value) in request.headers) {
                connection.setRequestProperty(name, value)
            }
            if (request.bodyBytes != null) {
                connection.doOutput = true
                if (shouldUseFixedLengthStreaming(request.bodyBytes.size)) {
                    connection.setFixedLengthStreamingMode(request.bodyBytes.size)
                }
            }
            if (request.isCancelled()) {
                throw TransportException(
                    message = "Permintaan dibatalkan.",
                    dispatch = TransportDispatchPhase.NOT_DISPATCHED,
                    code = TransportErrorCode.CANCELLED,
                )
            }
            val dynamicHeaders = request.beforeConnect()
            for ((name, value) in dynamicHeaders) {
                connection.setRequestProperty(name, value)
            }
            if (request.isCancelled()) {
                throw TransportException(
                    message = "Permintaan dibatalkan.",
                    dispatch = TransportDispatchPhase.NOT_DISPATCHED,
                    code = TransportErrorCode.CANCELLED,
                )
            }
            try {
                connection.connect()
            } catch (error: Exception) {
                if (request.isCancelled()) {
                    throw TransportException(
                        message = "Permintaan dibatalkan.",
                        dispatch = TransportDispatchPhase.NOT_DISPATCHED,
                        code = TransportErrorCode.CANCELLED,
                        cause = error,
                    )
                }
                throw classifyPreConnectFailure(error)
            }
            if (request.isCancelled()) {
                throw TransportException(
                    message = "Permintaan dibatalkan.",
                    dispatch = TransportDispatchPhase.NOT_DISPATCHED,
                    code = TransportErrorCode.CANCELLED,
                )
            }

            dispatched = true
            request.onDispatched()
            val status: Int
            val headerFields: Map<String?, List<String>>?
            try {
                request.bodyBytes?.let { bytes ->
                    connection.outputStream.use { it.write(bytes) }
                }
                status = connection.responseCode
                headerFields = connection.headerFields
            } catch (error: Exception) {
                if (request.isCancelled()) {
                    throw TransportException(
                        message = "Permintaan dibatalkan.",
                        dispatch = TransportDispatchPhase.POSSIBLY_DISPATCHED,
                        code = TransportErrorCode.CANCELLED,
                        cause = error,
                    )
                }
                throw classifyPostDispatchFailure(error)
            }

            if (request.handleStatusOnly(status, headerFields)) {
                return HttpExchangeResponse(
                    status = status,
                    contentType = connection.contentType,
                    contentDisposition = connection.getHeaderField("Content-Disposition"),
                    headerFields = headerFields,
                    body = ByteArray(0),
                    shortCircuited = true,
                )
            }

            if (status in 300..399) {
                throw TransportException(
                    message = "Server mengalihkan permintaan. Gunakan URL server tujuan langsung.",
                    dispatch = TransportDispatchPhase.POSSIBLY_DISPATCHED,
                    code = TransportErrorCode.REDIRECT_BLOCKED,
                )
            }

            request.onResponseHeaders(status, headerFields)

            val data = ByteArrayOutputStream()
            try {
                (if (status >= 400) connection.errorStream else connection.inputStream)?.use { input ->
                    val buffer = ByteArray(8192)
                    while (true) {
                        val size = input.read(buffer)
                        if (size < 0) break
                        if (data.size() + size > request.maxResponseBytes) {
                            throw TransportException(
                                message = "Respons server terlalu besar.",
                                dispatch = TransportDispatchPhase.POSSIBLY_DISPATCHED,
                                code = TransportErrorCode.RESPONSE_TOO_LARGE,
                            )
                        }
                        data.write(buffer, 0, size)
                    }
                }
            } catch (error: Exception) {
                if (request.isCancelled()) {
                    throw TransportException(
                        message = "Permintaan dibatalkan.",
                        dispatch = TransportDispatchPhase.POSSIBLY_DISPATCHED,
                        code = TransportErrorCode.CANCELLED,
                        cause = error,
                    )
                }
                throw classifyPostDispatchFailure(error)
            }

            return HttpExchangeResponse(
                status = status,
                contentType = connection.contentType,
                contentDisposition = connection.getHeaderField("Content-Disposition"),
                headerFields = headerFields,
                body = data.toByteArray(),
            )
        } catch (error: TransportException) {
            throw error
        } catch (error: Exception) {
            if (dispatched) throw classifyPostDispatchFailure(error)
            throw classifyPreConnectFailure(error)
        } finally {
            connection.disconnect()
        }
    }
}

internal class NativeHttpTransport(
    private val adapter: HttpExchangeAdapter,
    private val criticalExecutor: ExecutorService = Executors.newFixedThreadPool(2),
    private val apiExecutor: ExecutorService = Executors.newFixedThreadPool(6),
    private val fileExecutor: ExecutorService = Executors.newFixedThreadPool(3),
    private val diagnosticExecutor: ExecutorService =
        ThreadPoolExecutor(0, 1, 30, TimeUnit.SECONDS, SynchronousQueue()),
    private val cancelExecutor: ExecutorService = Executors.newCachedThreadPool(),
    private val nowMs: () -> Long = { System.currentTimeMillis() },
    private val idleEvictMs: Long = DEFAULT_IDLE_EVICT_MS,
) {
    private val epoch = AtomicLong(1L)
    private val lastCompletedAtMs = AtomicLong(0L)
    private val active = ConcurrentHashMap<String, ActiveExchange>()

    internal class ActiveExchange {
        val cancelled = AtomicBoolean(false)
        val cancelHandle = AtomicReference<(() -> Unit)?>(null)
        val future = AtomicReference<Future<*>?>(null)
    }

    fun currentEpoch(): Long = epoch.get()

    fun markPoolStale(@Suppress("UNUSED_PARAMETER") reason: String): Long =
        epoch.incrementAndGet()

    private fun epochForNewRequest(): Long {
        val last = lastCompletedAtMs.get()
        val now = nowMs()
        if (last > 0L && now - last >= idleEvictMs) {
            if (lastCompletedAtMs.compareAndSet(last, now)) {
                return epoch.incrementAndGet()
            }
        }
        return epoch.get()
    }

    fun executorFor(lane: TransportLane): ExecutorService =
        when (lane) {
            TransportLane.CRITICAL -> criticalExecutor
            TransportLane.API -> apiExecutor
            TransportLane.FILE -> fileExecutor
            TransportLane.DIAGNOSTIC -> diagnosticExecutor
        }

    fun submit(
        lane: TransportLane,
        requestId: String?,
        task: (ExchangeHandle) -> Unit,
        onRejected: (RejectedExecutionException) -> Unit,
    ) {
        val state = ActiveExchange()
        val trackedId = requestId?.takeIf { it.isNotBlank() }
        if (trackedId != null) {
            active[trackedId] = state
        }
        val handle = ExchangeHandle(this, state)
        try {
            val future = executorFor(lane).submit {
                try {
                    task(handle)
                } finally {
                    if (trackedId != null) active.remove(trackedId, state)
                }
            }
            state.future.set(future)
            if (state.cancelled.get()) {
                future.cancel(true)
            }
        } catch (error: RejectedExecutionException) {
            if (trackedId != null) active.remove(trackedId, state)
            onRejected(error)
        }
    }

    fun execute(
        handle: ExchangeHandle,
        uri: URI,
        method: String,
        headers: Map<String, String>,
        bodyBytes: ByteArray?,
        connectTimeoutMs: Int,
        readTimeoutMs: Int,
        maxResponseBytes: Int,
        beforeConnect: () -> Map<String, String>,
        handleStatusOnly: (status: Int, headers: Map<String?, List<String>>?) -> Boolean = { _, _ -> false },
        onResponseHeaders: (status: Int, headers: Map<String?, List<String>>?) -> Unit = { _, _ -> },
    ): HttpExchangeResponse {
        val requestEpoch = epochForNewRequest()
        if (handle.isCancelled()) {
            throw TransportException(
                message = "Permintaan dibatalkan.",
                dispatch = TransportDispatchPhase.NOT_DISPATCHED,
                code = TransportErrorCode.CANCELLED,
            )
        }
        val dispatched = AtomicBoolean(false)
        try {
            val response = adapter.execute(
                HttpExchangeRequest(
                    uri = uri,
                    method = method,
                    headers = headers,
                    bodyBytes = bodyBytes,
                    connectTimeoutMs = connectTimeoutMs,
                    readTimeoutMs = readTimeoutMs,
                    maxResponseBytes = maxResponseBytes,
                    connectionEpoch = requestEpoch,
                    isCancelled = handle::isCancelled,
                    registerCancelHandle = { cancelFn -> handle.bindCancelHandle(cancelFn) },
                    beforeConnect = beforeConnect,
                    onDispatched = { dispatched.set(true) },
                    handleStatusOnly = handleStatusOnly,
                    onResponseHeaders = onResponseHeaders,
                ),
            )
            lastCompletedAtMs.set(nowMs())
            return response
        } catch (error: TransportException) {
            if (error.code in setOf(
                    TransportErrorCode.CONNECT_FAILED,
                    TransportErrorCode.TLS_FAILED,
                    TransportErrorCode.TIMEOUT_CONNECT,
                    TransportErrorCode.TIMEOUT_READ,
                    TransportErrorCode.IO_AFTER_DISPATCH,
                )
            ) {
                epoch.incrementAndGet()
            }
            throw error
        } catch (error: Exception) {
            if (handle.isCancelled()) {
                throw TransportException(
                    message = "Permintaan dibatalkan.",
                    dispatch =
                        if (dispatched.get()) TransportDispatchPhase.POSSIBLY_DISPATCHED
                        else TransportDispatchPhase.NOT_DISPATCHED,
                    code = TransportErrorCode.CANCELLED,
                    cause = error,
                )
            }
            val classified =
                if (dispatched.get()) classifyPostDispatchFailure(error)
                else classifyPreConnectFailure(error)
            epoch.incrementAndGet()
            throw classified
        }
    }

    fun cancel(requestId: String): Boolean {
        val state = active.remove(requestId) ?: return false
        state.cancelled.set(true)
        state.cancelHandle.get()?.let { fn ->
            runCatching { cancelExecutor.execute { runCatching { fn() } } }
        }
        state.future.get()?.cancel(true)
        return true
    }

    fun shutdown() {
        active.values.forEach { state ->
            state.cancelled.set(true)
            state.cancelHandle.get()?.let { runCatching { it() } }
            state.future.get()?.cancel(true)
        }
        active.clear()
        criticalExecutor.shutdownNow()
        apiExecutor.shutdownNow()
        fileExecutor.shutdownNow()
        diagnosticExecutor.shutdownNow()
        cancelExecutor.shutdownNow()
    }

    internal class ExchangeHandle(
        @Suppress("UNUSED_PARAMETER") private val transport: NativeHttpTransport,
        private val state: ActiveExchange,
    ) {
        fun isCancelled(): Boolean = state.cancelled.get()

        fun bindCancelHandle(cancelFn: () -> Unit) {
            state.cancelHandle.set(cancelFn)
            if (state.cancelled.get()) {
                runCatching { cancelFn() }
            }
        }
    }
}
