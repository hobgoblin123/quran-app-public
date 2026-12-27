package indopak.quran

import android.app.Activity
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Insets
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.MotionEvent
import android.view.ViewGroup
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.window.OnBackInvokedDispatcher
import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.io.IOException

private const val HOST = "app.invalid"
private const val HOME = "https://$HOST/index.html"
private const val AWAKE_MS = 10 * 60 * 1000L // a page of large print takes minutes; a phone put down must not stay lit
private val TYPES = mapOf(
    "html" to "text/html", "css" to "text/css", "js" to "text/javascript", "json" to "application/json",
    "svg" to "image/svg+xml", "txt" to "text/plain", "ttf" to "font/ttf", "otf" to "font/otf",
)

class MainActivity : Activity() {
    private lateinit var web: WebView
    private lateinit var root: FrameLayout
    private var loaded = false
    private val handler = Handler(Looper.getMainLooper())
    private val sleep = Runnable { window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
    private val saved by lazy { getSharedPreferences("phone", MODE_PRIVATE) }

    // what the page knows as Phone; called on the WebView's own thread
    private inner class Phone {
        @JavascriptInterface
        fun load(key: String): String? = saved.getString(key, null)

        // commit: on the disk, whole, when this returns
        @JavascriptInterface
        fun save(key: String, text: String) {
            saved.edit().putString(key, text).commit()
            if (key == "widget") Widget.draw(applicationContext)
            if (key == "state") runOnUiThread { paint() }
        }

        @JavascriptInterface
        fun textScale(): Float = resources.configuration.fontScale

        @JavascriptInterface
        fun pinWidget(): Boolean = Widget.pin(applicationContext)
    }

    private fun cream() = try {
        JSONObject(saved.getString("state", null) ?: "{}").optString("paper") == "cream"
    } catch (_: org.json.JSONException) {
        false // an unreadable record is the page's to tell
    }

    // behind the page and under the button bar; the next start's splash too
    private fun paint() {
        val cream = cream()
        val colour = getColor(if (cream) R.color.paper_warm else R.color.paper)
        root.setBackgroundColor(colour)
        web.setBackgroundColor(colour)
        splashScreen.setSplashScreenTheme(if (cream) R.style.Quran_Cream else R.style.Quran)
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        web = WebView(this)
        root = FrameLayout(this)
        root.addView(web)
        paint()
        setContentView(root)
        fillScreen()

        web.settings.apply {
            javaScriptEnabled = true
            textZoom = 100 // Arabic never follows the phone's font size
            setSupportZoom(false)
            isAlgorithmicDarkeningAllowed = false
            allowFileAccess = false
            allowContentAccess = false
        }
        web.addJavascriptInterface(Phone(), "Phone")
        web.webViewClient = Client()
        onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) {
            web.evaluateJavascript("globalThis.App?.back() === true") { if (it != "true") moveTaskToBack(true) }
        }
        // not after a restart of our own: then Home, as the record says
        val read = state == null && intent.hasExtra(Widget.READ)
        web.loadUrl(if (read) "$HOME#read" else HOME)
    }

    // under the camera, status bar away, padded by what really covers the screen
    private fun fillScreen() {
        window.attributes = window.attributes.apply {
            layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
        }
        window.setDecorFitsSystemWindows(false)
        window.isNavigationBarContrastEnforced = false
        window.insetsController?.apply {
            val light = WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS or WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
            setSystemBarsAppearance(light, light)
            systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            hide(WindowInsets.Type.statusBars())
        }
        root.setOnApplyWindowInsetsListener { view, insets ->
            val types = WindowInsets.Type.systemBars() or WindowInsets.Type.ime()
            val covered = insets.getInsets(types)
            view.setPadding(covered.left, covered.top, covered.right, covered.bottom)
            // the page is told of none, so env(safe-area-inset-*) is 0
            WindowInsets.Builder(insets)
                .setInsets(types or WindowInsets.Type.displayCutout(), Insets.NONE)
                .setDisplayCutout(null)
                .build()
        }
    }

    private inner class Client : WebViewClient() {
        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse {
            val url = request.url
            val name = url.pathSegments.singleOrNull()
            val type = TYPES[name?.substringAfterLast('.')]
            if (url.scheme == "https" && url.host == HOST && name != null && type != null) {
                try {
                    return WebResourceResponse(type, if (type.startsWith("font")) null else "utf-8", assets.open(name))
                } catch (_: IOException) {
                }
            }
            return WebResourceResponse("text/plain", "utf-8", 404, "Not Found", emptyMap(), ByteArrayInputStream(ByteArray(0)))
        }

        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = request.url.host != HOST

        override fun onPageFinished(view: WebView, url: String) {
            loaded = true
        }

        // the page's process died: the app must not; a new page reads the record
        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            (view.parent as ViewGroup).removeView(view)
            view.destroy()
            recreate()
            return true
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        if (!intent.hasExtra(Widget.READ)) return
        if (loaded) web.evaluateJavascript("location.hash = 'read'", null) else web.loadUrl("$HOME#read")
    }

    override fun dispatchTouchEvent(event: MotionEvent): Boolean {
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        handler.removeCallbacks(sleep)
        handler.postDelayed(sleep, AWAKE_MS)
        return super.dispatchTouchEvent(event)
    }

    override fun onConfigurationChanged(config: Configuration) {
        super.onConfigurationChanged(config)
        root.requestApplyInsets()
    }

    override fun onDestroy() {
        handler.removeCallbacks(sleep)
        // or the old page lives on after a change of font scale, with its old record
        root.removeView(web)
        web.destroy()
        super.onDestroy()
    }
}
