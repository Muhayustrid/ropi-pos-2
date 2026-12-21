package id.ropi.pos2

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.EOFException
import java.net.ConnectException
import java.net.SocketTimeoutException
import java.net.URI
import java.net.UnknownHostException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.atomic.AtomicReference
import javax.net.ssl.SSLHandshakeException

class NativeHttpTransportTest {
    private val uri = URI("https://pos2.example.test/api/method/ropi_pos_2.api.cashier.submit_order")

    private fun runBlocking(
        transport: NativeHttpTransport,
        lane: TransportLane = TransportLane.CRITICAL,
        requestId: String? = null,
        beforeConnect: () -> Map<String, String> = { emptyMap() },
    ): HttpExchangeResponse {
        val done = CountDownLatch(1)
        val result = AtomicReference<Result<HttpExchangeResponse>>()
        transport.submit(
            lane = lane,
            requestId = requestId,
            task = { handle ->
                val out = runCatching {
                    transport.execute(
                        handle = handle,
                        uri = uri,
                        method = "POST",
                        headers = mapOf("content-type" to "application/json"),
                        bodyBytes = "{}".toByteArray(),
                        connectTimeoutMs = 4000,
                        readTimeoutMs = 4000,
                        maxResponseBytes = 1024 * 1024,
                        beforeConnect = beforeConnect,
                    )
                }
                result.set(out)
                done.countDown()
            },
            onRejected = {
                result.set(Result.failure(it))
                done.countDown()
            },
        )
        assertTrue("transport task timed out", done.await(5, TimeUnit.SECONDS))
        return result.get().getOrThrow()
    }

    @Test fun idleThresholdBumpsConnectionEpochAutomatically() {
        val clock = AtomicLong(1_000L)
        val seenEpochs = mutableListOf<Long>()
        val transport = NativeHttpTransport(
            adapter = object : HttpExchangeAdapter {
                override fun execute(request: HttpExchangeRequest): HttpExchangeResponse {
                    seenEpochs.add(request.connectionEpoch)
                    return HttpExchangeResponse(200, "application/json", null, emptyMap(), "{}".toByteArray())
                }
            },
            nowMs = { clock.get() },
            idleEvictMs = 45_000L,
        )
        try {
            runBlocking(transport)
            clock.addAndGet(10_000L)
            runBlocking(transport)
            clock.addAndGet(45_000L)
            runBlocking(transport)
            assertEquals(listOf(1L, 1L, 2L), seenEpochs)
        } finally {
            transport.shutdown()
        }
    }

    @Test fun markPoolStaleBumpsEpoch() {
        val transport = NativeHttpTransport(
            adapter = object : HttpExchangeAdapter {
                override fun execute(request: HttpExchangeRequest): HttpExchangeResponse =
                    HttpExchangeResponse(200, "application/json", null, emptyMap(), ByteArray(0))
            },
        )
        try {
            assertEquals(1L, transport.currentEpoch())
            assertEquals(2L, transport.markPoolStale("app-resume"))
            assertEquals(2L, transport.currentEpoch())
        } finally {
            transport.shutdown()
        }
    }

    @Test fun preDispatchFailuresReturnNotDispatchedAndBumpEpoch() {
        val cases = listOf(
            ConnectException("refused") to TransportErrorCode.CONNECT_FAILED,
            UnknownHostException("no dns") to TransportErrorCode.CONNECT_FAILED,
            SSLHandshakeException("tls") to TransportErrorCode.TLS_FAILED,
            SocketTimeoutException("connect timeout") to TransportErrorCode.TIMEOUT_CONNECT,
        )
        for ((cause, expectedCode) in cases) {
            val transport = NativeHttpTransport(
                adapter = object : HttpExchangeAdapter {
                    override fun execute(request: HttpExchangeRequest): HttpExchangeResponse {
                        throw classifyPreConnectFailure(cause)
                    }
                },
            )
            try {
                try {
                    runBlocking(transport)
                    fail("Expected TransportException for $cause")
                } catch (err: TransportException) {
                    assertEquals(TransportDispatchPhase.NOT_DISPATCHED, err.dispatch)
                    assertEquals(expectedCode, err.code)
                    assertEquals(2L, transport.currentEpoch())
                }
            } finally {
                transport.shutdown()
            }
        }
    }

    @Test fun postDispatchFailuresReturnPossiblyDispatchedAndBumpEpoch() {
        val cases = listOf(
            SocketTimeoutException("read timeout") to TransportErrorCode.TIMEOUT_READ,
            EOFException("unexpected eof") to TransportErrorCode.IO_AFTER_DISPATCH,
        )
        for ((cause, expectedCode) in cases) {
            val transport = NativeHttpTransport(
                adapter = object : HttpExchangeAdapter {
                    override fun execute(request: HttpExchangeRequest): HttpExchangeResponse {
                        request.onDispatched()
                        throw classifyPostDispatchFailure(cause)
                    }
                },
            )
            try {
                try {
                    runBlocking(transport)
                    fail("Expected TransportException for $cause")
                } catch (err: TransportException) {
                    assertEquals(TransportDispatchPhase.POSSIBLY_DISPATCHED, err.dispatch)
                    assertEquals(expectedCode, err.code)
                    assertEquals(2L, transport.currentEpoch())
                }
            } finally {
                transport.shutdown()
            }
        }
    }

    @Test fun cancelInvokesCancelHandleImmediately() {
        val started = CountDownLatch(1)
        val cancelInvoked = CountDownLatch(1)
        val release = CountDownLatch(1)
        val done = CountDownLatch(1)
        val outcome = AtomicReference<Throwable?>()
        val transport = NativeHttpTransport(
            adapter = object : HttpExchangeAdapter {
                override fun execute(request: HttpExchangeRequest): HttpExchangeResponse {
                    request.registerCancelHandle {
                        cancelInvoked.countDown()
                        release.countDown()
                    }
                    started.countDown()
                    release.await(5, TimeUnit.SECONDS)
                    throw TransportException(
                        "Permintaan dibatalkan.",
                        TransportDispatchPhase.NOT_DISPATCHED,
                        TransportErrorCode.CANCELLED,
                    )
                }
            },
        )
        try {
            transport.submit(
                lane = TransportLane.API,
                requestId = "req-cancel-1",
                task = { handle ->
                    val err = runCatching {
                        transport.execute(
                            handle = handle,
                            uri = uri,
                            method = "POST",
                            headers = emptyMap(),
                            bodyBytes = null,
                            connectTimeoutMs = 4000,
                            readTimeoutMs = 4000,
                            maxResponseBytes = 1024,
                            beforeConnect = { emptyMap() },
                        )
                    }.exceptionOrNull()
                    outcome.set(err)
                    done.countDown()
                },
                onRejected = { done.countDown() },
            )
            assertTrue(started.await(3, TimeUnit.SECONDS))
            assertTrue(transport.cancel("req-cancel-1"))
            assertTrue(cancelInvoked.await(3, TimeUnit.SECONDS))
            assertTrue(done.await(3, TimeUnit.SECONDS))
            val err = outcome.get() as TransportException
            assertEquals(TransportDispatchPhase.NOT_DISPATCHED, err.dispatch)
            assertEquals(TransportErrorCode.CANCELLED, err.code)
        } finally {
            transport.shutdown()
        }
    }

    @Test fun sessionGenerationChangeFailsNotDispatched() {
        val transport = NativeHttpTransport(
            adapter = object : HttpExchangeAdapter {
                override fun execute(request: HttpExchangeRequest): HttpExchangeResponse {
                    request.beforeConnect()
                    return HttpExchangeResponse(200, "application/json", null, emptyMap(), ByteArray(0))
                }
            },
        )
        try {
            try {
                runBlocking(transport, beforeConnect = {
                    throw TransportException(
                        "Sesi POS telah berubah.",
                        TransportDispatchPhase.NOT_DISPATCHED,
                        TransportErrorCode.SESSION_CHANGED,
                    )
                })
                fail("Expected SESSION_CHANGED")
            } catch (err: TransportException) {
                assertEquals(TransportDispatchPhase.NOT_DISPATCHED, err.dispatch)
                assertEquals(TransportErrorCode.SESSION_CHANGED, err.code)
                assertEquals(1L, transport.currentEpoch())
            }
        } finally {
            transport.shutdown()
        }
    }

    @Test fun criticalLaneCompletesEvenWhenApiPoolIsSaturated() {
        val releaseApi = CountDownLatch(1)
        val allApiStarted = CountDownLatch(6)
        val criticalCompleted = AtomicBoolean(false)
        val apiDone = CountDownLatch(6)
        val transport = NativeHttpTransport(
            adapter = object : HttpExchangeAdapter {
                override fun execute(request: HttpExchangeRequest): HttpExchangeResponse {
                    if (request.headers["x-lane"] == "api") {
                        allApiStarted.countDown()
                        releaseApi.await(5, TimeUnit.SECONDS)
                    } else {
                        criticalCompleted.set(true)
                    }
                    return HttpExchangeResponse(200, "application/json", null, emptyMap(), "{}".toByteArray())
                }
            },
        )
        try {
            repeat(6) {
                transport.submit(
                    lane = TransportLane.API,
                    requestId = null,
                    task = { handle ->
                        try {
                            transport.execute(
                                handle = handle,
                                uri = uri,
                                method = "GET",
                                headers = mapOf("x-lane" to "api"),
                                bodyBytes = null,
                                connectTimeoutMs = 4000,
                                readTimeoutMs = 4000,
                                maxResponseBytes = 1024,
                                beforeConnect = { emptyMap() },
                            )
                        } finally {
                            apiDone.countDown()
                        }
                    },
                    onRejected = { apiDone.countDown() },
                )
            }
            assertTrue(allApiStarted.await(3, TimeUnit.SECONDS))
            val res = runBlocking(transport, lane = TransportLane.CRITICAL)
            assertEquals(200, res.status)
            assertTrue(criticalCompleted.get())
        } finally {
            releaseApi.countDown()
            apiDone.await(3, TimeUnit.SECONDS)
            transport.shutdown()
        }
    }

    @Test fun streamingThresholdAndLaneSelection() {
        assertFalse(shouldUseFixedLengthStreaming(0))
        assertFalse(shouldUseFixedLengthStreaming(1024 * 1024))
        assertTrue(shouldUseFixedLengthStreaming(1024 * 1024 + 1))

        assertEquals(
            TransportLane.CRITICAL,
            selectTransportLane("/api/method/ropi_pos_2.api.cashier.submit_order", "POST", DIAGNOSTIC_PATH),
        )
        assertEquals(
            TransportLane.CRITICAL,
            selectTransportLane("/api/method/ropi_pos_2.api.orders.void_order?x=1", "POST", DIAGNOSTIC_PATH),
        )
        assertEquals(
            TransportLane.CRITICAL,
            selectTransportLane("/api/method/ropi_pos_2.api.orders.create_return", "POST", DIAGNOSTIC_PATH),
        )
        assertEquals(
            TransportLane.CRITICAL,
            selectTransportLane("/api/method/ropi_pos_2.api.shifts.open_shift", "POST", DIAGNOSTIC_PATH),
        )
        assertEquals(
            TransportLane.CRITICAL,
            selectTransportLane("/api/method/ropi_pos_2.api.shifts.close_shift", "POST", DIAGNOSTIC_PATH),
        )
        assertEquals(
            TransportLane.CRITICAL,
            selectTransportLane("/api/method/ropi_pos_2.api.shifts.force_close_shift", "POST", DIAGNOSTIC_PATH),
        )
        assertEquals(
            TransportLane.CRITICAL,
            selectTransportLane("/api/method/ropi_pos_2.api.auth.login", "POST", DIAGNOSTIC_PATH),
        )
        assertEquals(
            TransportLane.CRITICAL,
            selectTransportLane("/api/method/ropi_pos_2.api.auth.logout", "POST", DIAGNOSTIC_PATH),
        )
        assertEquals(
            TransportLane.CRITICAL,
            selectTransportLane("/api/method/ropi_pos_2.api.auth.get_context", "GET", DIAGNOSTIC_PATH),
        )
        assertEquals(
            TransportLane.CRITICAL,
            selectTransportLane("/api/method/ping", "GET", DIAGNOSTIC_PATH),
        )
        assertEquals(
            TransportLane.API,
            selectTransportLane("/api/method/ropi_pos_2.api.reports.get_sales_summary", "POST", DIAGNOSTIC_PATH),
        )
        assertEquals(
            TransportLane.FILE,
            selectTransportLane("/files/item.png", "GET", DIAGNOSTIC_PATH),
        )
        assertEquals(
            TransportLane.DIAGNOSTIC,
            selectTransportLane(DIAGNOSTIC_PATH, "POST", DIAGNOSTIC_PATH),
        )
    }
}
