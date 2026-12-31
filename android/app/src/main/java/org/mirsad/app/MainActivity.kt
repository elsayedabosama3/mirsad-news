package org.mirsad.app

import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.ComponentActivity

/**
 * مِرصد — غلاف أندرويد حوالين نسخة الويب الكحلي الداكن.
 *
 * التطبيق بيفتح على https://elsayedabosama3.github.io/mirsad-news/ مباشرة، من غير
 * أي شاشة دخول أو بوابة جهاز (قاعدة المستخدم: التطبيق يفتح على طول). أي لينك
 * برّه دومين المنصة بيتفتح في المتصفح، والرجوع جوه التطبيق بيرجع خطوة في الويب.
 */
class MainActivity : ComponentActivity() {

    private lateinit var web: WebView
    private lateinit var errorView: LinearLayout

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val root = FrameLayout(this).apply { setBackgroundColor(NAVY) }

        web = WebView(this).apply {
            layoutParams = FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
            setBackgroundColor(NAVY)
            settings.apply {
                javaScriptEnabled = true
                domStorageEnabled = true
                databaseEnabled = true
                loadsImagesAutomatically = true
                mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
                cacheMode = WebSettings.LOAD_DEFAULT
                mediaPlaybackRequiresUserGesture = true
                userAgentString = "$userAgentString MirsadApp"
            }
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                    val url = request.url
                    if (url.host == HOME_HOST) return false
                    return openOutside(url)
                }

                override fun onPageFinished(view: WebView, url: String) {
                    errorView.visibility = View.GONE
                    view.visibility = View.VISIBLE
                }

                override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                    if (request.isForMainFrame) showError()
                }
            }
            loadUrl(HOME_URL)
        }

        errorView = buildErrorView()
        root.addView(web)
        root.addView(errorView)
        setContentView(root)
    }

    private fun buildErrorView(): LinearLayout {
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = android.view.Gravity.CENTER
            setBackgroundColor(NAVY)
            visibility = View.GONE
            layoutParams = FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        }
        box.addView(TextView(this).apply {
            text = "تعذّر الاتصال بمِرصد"
            setTextColor(TEXT)
            textSize = 20f
        })
        box.addView(TextView(this).apply {
            text = "اتأكد من الإنترنت وجرّب تاني."
            setTextColor(MUTED)
            textSize = 14f
            setPadding(0, 16, 0, 32)
        })
        box.addView(TextView(this).apply {
            text = "إعادة المحاولة"
            setTextColor(ACCENT)
            textSize = 16f
            setPadding(24, 24, 24, 24)
            setOnClickListener {
                errorView.visibility = View.GONE
                web.visibility = View.VISIBLE
                web.reload()
            }
        })
        return box
    }

    private fun showError() {
        web.visibility = View.INVISIBLE
        errorView.visibility = View.VISIBLE
    }

    private fun openOutside(uri: Uri): Boolean {
        return try {
            startActivity(Intent(Intent.ACTION_VIEW, uri))
            true
        } catch (e: ActivityNotFoundException) {
            false
        }
    }

    override fun onBackPressed() {
        if (this::web.isInitialized && web.canGoBack()) {
            web.goBack()
            return
        }
        @Suppress("DEPRECATION")
        super.onBackPressed()
    }

    override fun onDestroy() {
        if (this::web.isInitialized) web.destroy()
        super.onDestroy()
    }

    companion object {
        private const val HOME_URL = "https://elsayedabosama3.github.io/mirsad-news/"
        private const val HOME_HOST = "elsayedabosama3.github.io"
        private val NAVY = Color.parseColor("#0B1220")
        private val TEXT = Color.parseColor("#E8EEF7")
        private val MUTED = Color.parseColor("#93A3B8")
        private val ACCENT = Color.parseColor("#45B8EB")
    }
}
