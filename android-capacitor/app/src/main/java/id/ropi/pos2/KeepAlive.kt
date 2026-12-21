package id.ropi.pos2

import android.Manifest
import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.view.WindowManager
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin

/** Device options, both on by default: keep the screen on, keep running in the background. */
object KeepAlive {
    private const val PREFS = "keep_alive"
    private const val SCREEN = "screen_on"
    private const val BACKGROUND = "background"

    private fun prefs(context: Context) = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
    fun screenOn(context: Context) = prefs(context).getBoolean(SCREEN, true)
    fun background(context: Context) = prefs(context).getBoolean(BACKGROUND, true)

    fun save(context: Context, screenOn: Boolean?, background: Boolean?) {
        prefs(context).edit().apply {
            screenOn?.let { putBoolean(SCREEN, it) }
            background?.let { putBoolean(BACKGROUND, it) }
        }.apply()
    }

    fun apply(activity: Activity) {
        if (screenOn(activity)) activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        else activity.window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val service = Intent(activity, KeepAliveService::class.java)
        if (background(activity)) {
            if (Build.VERSION.SDK_INT >= 33 &&
                ContextCompat.checkSelfPermission(activity, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
            ) ActivityCompat.requestPermissions(activity, arrayOf(Manifest.permission.POST_NOTIFICATIONS), 41)
            try {
                ContextCompat.startForegroundService(activity, service)
            } catch (_: Exception) {
            }
        } else {
            activity.stopService(service)
        }
    }
}

/**
 * Keeps the process alive while ROPI POS 2 is in the background so shift timers
 * and pending print tasks are not interrupted prematurely.
 */
class KeepAliveService : Service() {
    private var wakeLock: PowerManager.WakeLock? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val manager = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= 26) {
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL, "ROPI POS 2 aktif", NotificationManager.IMPORTANCE_LOW),
            )
        }
        val open = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_IMMUTABLE,
        )
        @Suppress("DEPRECATION")
        val builder = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(this, CHANNEL) else Notification.Builder(this)
        val notification = builder
            .setSmallIcon(R.mipmap.ropi_pos_2)
            .setContentTitle("ROPI POS 2 aktif")
            .setContentText("Shift dan cetak otomatis tetap berjalan di latar belakang.")
            .setContentIntent(open)
            .setOngoing(true)
            .build()
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(ID, notification)
        }
        if (wakeLock == null) {
            wakeLock = getSystemService(PowerManager::class.java)
                .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "ropi-pos-2:keep-alive")
                .apply {
                    setReferenceCounted(false)
                    acquire(WAKE_LOCK_MS)
                }
        }
        return START_NOT_STICKY
    }

    override fun onTaskRemoved(rootIntent: Intent?) {
        stopSelf()
    }

    override fun onDestroy() {
        wakeLock?.takeIf { it.isHeld }?.release()
        wakeLock = null
        super.onDestroy()
    }

    private companion object {
        const val CHANNEL = "keep_alive"
        const val ID = 4101
        const val WAKE_LOCK_MS = 12 * 60 * 60 * 1000L
    }
}

@CapacitorPlugin(name = "KeepAlive")
class KeepAlivePlugin : Plugin() {
    private fun state() = JSObject()
        .put("screenOn", KeepAlive.screenOn(context))
        .put("background", KeepAlive.background(context))

    @PluginMethod fun get(call: PluginCall) = call.resolve(state())

    @PluginMethod fun set(call: PluginCall) {
        KeepAlive.save(context, call.getBoolean("screenOn"), call.getBoolean("background"))
        activity.runOnUiThread {
            KeepAlive.apply(activity)
            call.resolve(state())
        }
    }
}
