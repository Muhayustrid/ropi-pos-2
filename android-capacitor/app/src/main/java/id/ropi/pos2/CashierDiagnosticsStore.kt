package id.ropi.pos2

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

internal class CashierDiagnosticsStore(private val context: Context) {
    private val prefs = context.getSharedPreferences("cashier_diagnostics", Context.MODE_PRIVATE)

    private fun read(): List<JSONObject> {
        val raw = runCatching { JSONArray(prefs.getString("events", "[]")) }.getOrElse { JSONArray() }
        return (0 until raw.length()).mapNotNull(raw::optJSONObject)
            .filter { it.optLong("at") >= System.currentTimeMillis() - 7 * 86_400_000L }
    }

    fun record(kind: String, origin: String?, bundle: String? = null) = synchronized(lock) {
        runCatching {
            val event = JSONObject().put("id", UUID.randomUUID().toString())
                .put("kind", kind).put("origin", origin.orEmpty())
                .put("at", System.currentTimeMillis()).put("version", diagnosticAppVersion(context))
            bundle?.takeIf { bundlePattern.matches(it) }?.let { event.put("bundle", it) }
            prefs.edit().putString("events", JSONArray((read() + event).takeLast(25)).toString()).commit()
        }
    }

    fun events(origin: String): JSONArray = synchronized(lock) {
        JSONArray(read().filter { it.optString("origin") == origin }.map { event ->
            JSONObject(event.toString()).apply { remove("origin") }
        })
    }

    fun acknowledge(origin: String, ids: Set<String>) = synchronized(lock) {
        prefs.edit().putString("events", JSONArray(read().filterNot {
            it.optString("origin") == origin && it.optString("id") in ids
        }).toString()).apply()
    }

    private companion object {
        val lock = Any()
        val bundlePattern = Regex("[0-9a-f]{16}")
    }
}

@Suppress("DEPRECATION")
internal fun diagnosticAppVersion(context: Context): String? = context.packageManager.getPackageInfo(context.packageName, 0)
    .versionName?.takeIf { Regex("[0-9]{1,5}(\\.[0-9]{1,5}){0,3}").matches(it) }
