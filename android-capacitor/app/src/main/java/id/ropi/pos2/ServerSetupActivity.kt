package id.ropi.pos2

import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.os.Bundle
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import java.util.concurrent.Executors

private fun Context.settings() = getSharedPreferences("server", Context.MODE_PRIVATE)
internal fun savedOrigin(context: Context) =
    ServerUrl.normalize(context.settings().getString("origin", "").orEmpty(), BuildConfig.DEBUG)
internal fun saveOrigin(context: Context, origin: String) {
    context.settings().edit().putString("origin", origin).apply()
}

class ServerSetupActivity : AppCompatActivity() {
    private val executor = Executors.newSingleThreadExecutor()
    private lateinit var input: EditText
    private lateinit var feedback: TextView
    private lateinit var submit: Button
    private fun dp(n: Int) = (n * resources.displayMetrics.density).toInt()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val selected = savedOrigin(this)
        if (selected != null && !intent.getBooleanExtra("edit", false)) {
            openPos()
            return
        }
        supportActionBar?.hide()
        val scroll = ScrollView(this).apply {
            isFillViewport = true
            setBackgroundColor(Color.rgb(246, 249, 253))
        }
        val body = LinearLayout(this).apply {
            gravity = Gravity.CENTER
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(28), dp(20), dp(28))
        }
        scroll.addView(body)
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(24), dp(20), dp(20))
            background = android.graphics.drawable.GradientDrawable().apply {
                setColor(Color.WHITE)
                cornerRadius = dp(18).toFloat()
                setStroke(dp(1), Color.rgb(219, 228, 240))
            }
        }
        body.addView(card, LinearLayout.LayoutParams(minOf(resources.displayMetrics.widthPixels - dp(40), dp(460)), -2))
        card.addView(
            ImageView(this).apply {
                setImageResource(R.mipmap.ropi_pos_2)
                importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
            },
            LinearLayout.LayoutParams(dp(64), dp(64)),
        )
        card.addView(TextView(this).apply {
            text = "Hubungkan ke server ROPI POS 2"
            textSize = 23f
            setTextColor(Color.rgb(19, 34, 55))
            setTypeface(typeface, android.graphics.Typeface.BOLD)
            setPadding(0, dp(12), 0, dp(8))
        })
        card.addView(TextView(this).apply {
            text = "Masukkan alamat server ROPI POS 2 yang digunakan outlet Anda."
            textSize = 15f
            setTextColor(Color.rgb(66, 85, 110))
            setPadding(0, 0, 0, dp(20))
        })
        input = EditText(this).apply {
            id = View.generateViewId()
            hint = "https://pos2.contoh.id"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            setSingleLine()
            minHeight = dp(48)
            setText(savedInstanceState?.getString("url") ?: selected.orEmpty())
            imeOptions = android.view.inputmethod.EditorInfo.IME_ACTION_GO
            setOnEditorActionListener { _, action, _ ->
                if (action == android.view.inputmethod.EditorInfo.IME_ACTION_GO) {
                    connect()
                    true
                } else {
                    false
                }
            }
        }
        card.addView(TextView(this).apply {
            text = "URL server"
            labelFor = input.id
            setTextColor(Color.rgb(19, 34, 55))
        })
        card.addView(input)
        feedback = TextView(this).apply {
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
            setTextColor(Color.rgb(151, 28, 32))
            setPadding(0, dp(8), 0, dp(8))
        }
        card.addView(feedback)
        submit = Button(this).apply {
            text = "Hubungkan"
            isAllCaps = false
            minimumHeight = dp(52)
            backgroundTintList = ColorStateList.valueOf(Color.rgb(0, 92, 176))
            setTextColor(Color.WHITE)
            setOnClickListener { connect() }
        }
        card.addView(submit)
        setContentView(scroll)
    }

    private fun connect() {
        if (!submit.isEnabled) return
        val origin = ServerUrl.normalize(input.text.toString(), BuildConfig.DEBUG)
        if (origin == null) {
            feedback.text = if (BuildConfig.DEBUG) {
                "Masukkan alamat HTTP atau HTTPS yang valid."
            } else {
                "Masukkan alamat HTTPS yang valid."
            }
            input.requestFocus()
            return
        }
        feedback.text = ""
        submit.isEnabled = false
        submit.text = "Memeriksa koneksi…"
        executor.execute {
            val success = pingOrigin(origin)
            runOnUiThread {
                if (isDestroyed || isFinishing) return@runOnUiThread
                if (success) {
                    saveOrigin(this, origin)
                    openPos()
                } else {
                    feedback.text = "Server ROPI POS 2 tidak merespons. Periksa alamat, sertifikat HTTPS, dan jaringan, lalu coba lagi."
                    submit.text = "Hubungkan"
                    submit.isEnabled = true
                }
            }
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        if (::input.isInitialized) outState.putString("url", input.text.toString())
        super.onSaveInstanceState(outState)
    }

    override fun onDestroy() {
        executor.shutdownNow()
        super.onDestroy()
    }

    private fun openPos() {
        startActivity(Intent(this, MainActivity::class.java))
        finish()
    }
}
