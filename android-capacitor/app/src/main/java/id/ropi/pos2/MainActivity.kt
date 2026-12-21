package id.ropi.pos2

import android.content.Context
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.AttributeSet
import android.util.Log
import android.view.ViewGroup
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.webkit.ScriptHandler
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.getcapacitor.Bridge
import com.getcapacitor.BridgeActivity
import com.getcapacitor.BridgeWebViewClient
import com.getcapacitor.CapConfig
import com.getcapacitor.CapacitorWebView
import com.getcapacitor.ServerPath
import org.json.JSONObject
import java.io.File

private class FrappeMediaWebViewClient(
    private val activeBridge: Bridge,
    private val rendererExited: (WebView) -> Unit,
) : BridgeWebViewClient(activeBridge) {
    override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
        rendererExited(view)
        return true
    }

    override fun shouldInterceptRequest(
        view: WebView,
        request: WebResourceRequest,
    ): WebResourceResponse? {
        val frappePlugin = activeBridge.getPlugin("FrappeConnection")?.instance as? FrappeConnectionPlugin
        frappePlugin?.interceptMediaRequest(request)?.let { return it }
        return super.shouldInterceptRequest(view, request)
    }
}

class OriginWebView(context: Context, attrs: AttributeSet) : CapacitorWebView(context, attrs) {
    override fun addJavascriptInterface(obj: Any, name: String) {
        check(name != "androidBridge") { "Bridge WebView lama tidak diizinkan." }
        super.addJavascriptInterface(obj, name)
    }
}

class MainActivity : BridgeActivity() {
    private var startBridge = false
    private var otaBootDirectory: File? = null
    private var diagnosticBundleId: String? = null
    private var diagnosticOrigin: String? = null
    private var diagnosticOriginScript: ScriptHandler? = null
    private var pausedAtElapsedMs: Long = 0L
    private val otaBootHandler = Handler(Looper.getMainLooper())

    override fun onCreate(savedInstanceState: Bundle?) {
        diagnosticOrigin = savedOrigin(this)
        if (diagnosticOrigin == null) {
            startBridge = false
            super.onCreate(savedInstanceState)
            openSetup()
            return
        }
        startBridge = WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER) &&
            WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)
        if (startBridge) {
            val isDebuggable = (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0
            config = CapConfig.Builder(this)
                .setStartPath("/ropi-pos-2/")
                .setHostname(APP_HOST)
                .setAndroidScheme("https")
                .setUseLegacyBridge(false)
                .setAllowMixedContent(false)
                .setWebContentsDebuggingEnabled(isDebuggable)
                .setLoggingEnabled(isDebuggable)
                .create()
            registerPlugin(PrinterPlugin::class.java)
            registerPlugin(IminPrinterPlugin::class.java)
            registerPlugin(FrappeConnectionPlugin::class.java)
            registerPlugin(KeepAlivePlugin::class.java)
            registerPlugin(ApkUpdaterPlugin::class.java)
            registerPlugin(WebBundleUpdaterPlugin::class.java)
            resolveOtaServerPath()?.let { bridgeBuilder.setServerPath(it) }
        }
        super.onCreate(savedInstanceState)
        KeepAlive.apply(this)
        if (!startBridge || bridge == null) {
            Toast.makeText(
                this,
                "URL tidak diizinkan atau Android System WebView perlu diperbarui.",
                Toast.LENGTH_LONG,
            ).show()
            openSetup()
            return
        }
        otaBootDirectory?.let { watchOtaBoot(bridge, it) }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                bridge?.webView?.evaluateJavascript(backScript) { result -> onBackResult(result) }
            }
        })
    }

    private var lastHomeBack = 0L

    // Cashier and Login return "home": first press warns, second press within
    // EXIT_WINDOW_MS closes the app. Any other route handles Back inside the SPA.
    private fun onBackResult(result: String?) {
        if (result != "\"home\"") {
            lastHomeBack = 0L
            return
        }
        val now = SystemClock.elapsedRealtime()
        if (now - lastHomeBack <= EXIT_WINDOW_MS) {
            finish()
            return
        }
        lastHomeBack = now
        Toast.makeText(this, "Tekan Kembali sekali lagi untuk keluar", Toast.LENGTH_SHORT).show()
    }

    private companion object {
        const val backScript = "window.__pos2Back ? window.__pos2Back() : ''"
        const val EXIT_WINDOW_MS = 2000L
        const val OTA_BOOT_TIMEOUT_MS = 15_000L
        const val OTA_BOOT_LOADING_TIMEOUT_MS = 45_000L
        const val OTA_BOOT_POLL_MS = 250L
        const val OTA_BOOT_ERROR_SCRIPT = """
            window.addEventListener('vite:preloadError', () => {
                if (document.documentElement.dataset.pos2Ready !== 'ready') {
                    document.documentElement.dataset.otaBootFailed = '1';
                }
            });
        """
        const val OTA_BOOT_STATUS_SCRIPT = """
            (() => {
                if (location.origin !== 'https://$APP_HOST') return '';
                if (document.documentElement.dataset.otaBootFailed) return 'failed';
                const readyState = document.documentElement.dataset.pos2Ready;
                if (!readyState) return '';
                return readyState === 'ready' ? 'ready' : 'loading';
            })()
        """
    }

    override fun load() {
        if (!startBridge) return
        try {
            findViewById<WebView>(com.getcapacitor.android.R.id.webview)?.let { webView ->
                val bundle = JSONObject.quote(otaBootDirectory?.name.orEmpty())
                val version = JSONObject.quote(runCatching { diagnosticAppVersion(this) }.getOrNull().orEmpty())
                WebViewCompat.addDocumentStartJavaScript(
                    webView,
                    "window.__pos2DiagnosticBundle=$bundle;window.__pos2DiagnosticVersion=$version;",
                    setOf("https://$APP_HOST"),
                )
                updateDiagnosticOrigin(webView)
                if (otaBootDirectory != null) {
                    WebViewCompat.addDocumentStartJavaScript(
                        webView,
                        OTA_BOOT_ERROR_SCRIPT,
                        setOf("https://$APP_HOST"),
                    )
                }
            }
            super.load()
            bridge?.let { activeBridge ->
                activeBridge.setWebViewClient(FrappeMediaWebViewClient(activeBridge) { view ->
                    val origin = diagnosticOrigin.takeIf { it == savedOrigin(this) }
                    CashierDiagnosticsStore(this).record("renderer-exit", origin, diagnosticBundleId)
                    otaBootDirectory = null
                    (view.parent as? ViewGroup)?.removeView(view)
                    view.destroy()
                    finish()
                })
            }
        } catch (_: IllegalStateException) {
            startBridge = false
        }
    }

    internal fun updateDiagnosticOrigin(webView: WebView) {
        diagnosticOrigin = savedOrigin(this)
        val origin = JSONObject.quote(diagnosticOrigin.orEmpty())
        diagnosticOriginScript?.remove()
        diagnosticOriginScript = WebViewCompat.addDocumentStartJavaScript(
            webView,
            "window.__pos2DiagnosticOrigin=$origin;",
            setOf("https://$APP_HOST"),
        )
    }

    override fun onPause() {
        pausedAtElapsedMs = SystemClock.elapsedRealtime()
        super.onPause()
    }

    override fun onResume() {
        super.onResume()
        val pausedAt = pausedAtElapsedMs
        if (pausedAt > 0L) {
            pausedAtElapsedMs = 0L
            val idleMs = (SystemClock.elapsedRealtime() - pausedAt).coerceAtLeast(0L)
            (bridge?.getPlugin("FrappeConnection")?.instance as? FrappeConnectionPlugin)?.onAppResumed(idleMs)
        }
    }

    override fun onDestroy() {
        otaBootDirectory = null
        otaBootHandler.removeCallbacksAndMessages(null)
        if (isFinishing) stopService(Intent(this, KeepAliveService::class.java))
        super.onDestroy()
    }

    private fun watchOtaBoot(activeBridge: Bridge, dir: File) {
        val store = WebBundleStore.forContext(this)
        fun isCurrentBoot() = otaBootDirectory == dir && activeBridge.serverBasePath == dir.absolutePath
        val timeout = Runnable {
            if (isCurrentBoot()) {
                otaBootDirectory = null
                Log.w("RopiPos2Boot", "OTA ${dir.name} did not render; rolling back.")
                CashierDiagnosticsStore(this).record("ota-rollback", diagnosticOrigin, dir.name)
                store.rejectBoot(dir.name)
                // Document-start scripts still identify the rejected bundle in this WebView.
                recreate()
            }
        }
        val noSplashTimeout = Runnable { timeout.run() }
        fun cancelBootTimeouts() {
            otaBootHandler.removeCallbacks(noSplashTimeout)
            otaBootHandler.removeCallbacks(timeout)
        }
        val probe = object : Runnable {
            override fun run() {
                if (!isCurrentBoot()) return
                activeBridge.webView.evaluateJavascript(OTA_BOOT_STATUS_SCRIPT) { status ->
                    if (!isCurrentBoot()) return@evaluateJavascript
                    when (status) {
                        "\"ready\"" -> {
                            otaBootDirectory = null
                            cancelBootTimeouts()
                            store.markReady(dir)
                        }
                        "\"failed\"" -> {
                            cancelBootTimeouts()
                            timeout.run()
                        }
                        "\"loading\"" -> {
                            // Keep waiting longer while auth/router initialize, bounded by the pending deadline.
                            otaBootHandler.removeCallbacks(noSplashTimeout)
                            otaBootHandler.postDelayed(this, 1000L)
                        }
                        else -> otaBootHandler.postDelayed(this, OTA_BOOT_POLL_MS)
                    }
                }
            }
        }
        otaBootHandler.postDelayed(noSplashTimeout, OTA_BOOT_TIMEOUT_MS)
        if (store.pendingBundleId() == dir.name) {
            otaBootHandler.postDelayed(timeout, OTA_BOOT_LOADING_TIMEOUT_MS)
        }
        otaBootHandler.postDelayed(probe, OTA_BOOT_POLL_MS)
    }

    private fun resolveOtaServerPath(): ServerPath? {
        val versionCode = runCatching {
            val info = packageManager.getPackageInfo(packageName, 0)
            if (Build.VERSION.SDK_INT >= 28) info.longVersionCode
            else @Suppress("DEPRECATION") info.versionCode.toLong()
        }.getOrNull() ?: return null
        val store = WebBundleStore.forContext(this)
        val previousFailure = store.failedBundleId()
        val dir = runCatching { store.resolveBootDirectory(versionCode) }.getOrNull()
        store.failedBundleId()?.takeIf { it != previousFailure }?.let {
            CashierDiagnosticsStore(this).record("ota-rejected", diagnosticOrigin, it)
        }
        if (dir == null) return null
        otaBootDirectory = dir
        diagnosticBundleId = dir.name
        return ServerPath(ServerPath.PathType.BASE_PATH, dir.absolutePath)
    }

    private fun openSetup() {
        startActivity(Intent(this, ServerSetupActivity::class.java).putExtra("edit", true))
        finish()
    }
}
