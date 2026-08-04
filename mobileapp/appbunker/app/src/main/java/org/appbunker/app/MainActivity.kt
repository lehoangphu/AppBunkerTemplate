package org.appbunker.app

import android.Manifest
import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import android.webkit.CookieManager
import android.webkit.GeolocationPermissions
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.activity.addCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.browser.customtabs.CustomTabsIntent
import androidx.core.content.ContextCompat
import androidx.credentials.CredentialManager
import androidx.credentials.GetCredentialRequest
import androidx.credentials.exceptions.GetCredentialException
import androidx.lifecycle.lifecycleScope
import com.google.android.libraries.identity.googleid.GetGoogleIdOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import kotlinx.coroutines.launch
import org.appbunker.app.databinding.ActivityMainBinding
import org.json.JSONObject

/**
 * The whole app: a WebView onto https://www.appbunker.org, with native Google Sign-In stitched into
 * the site's existing shared Flask session.
 *
 * The one non-obvious thing here is why sign-in is native at all. Google refuses to run its OAuth
 * consent screen inside an embedded WebView (it returns `disallowed_useragent`), so the site's own
 * "Sign in with Google" link — a plain navigation to `/auth/login` — simply cannot complete in this
 * app. We therefore intercept that navigation, run Google Sign-In natively through Credential
 * Manager, obtain an OpenID Connect ID token, and hand it to the backend's `POST /auth/native`. The
 * hand-off is done by a `fetch()` we inject into the page, so the `Set-Cookie` it returns lands in
 * *this WebView's* cookie jar and the entire site is instantly logged in — every app shares the one
 * session cookie, exactly as it does in a desktop browser.
 */
class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding
    private val webView: WebView get() = binding.webView
    private lateinit var credentialManager: CredentialManager

    // A single-shot continuation for whichever WebChromeClient permission prompt is in flight.
    private var pendingPermission: ((Boolean) -> Unit)? = null
    private val permissionLauncher =
        registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { result ->
            val granted = result.values.isNotEmpty() && result.values.all { it }
            pendingPermission?.invoke(granted)
            pendingPermission = null
        }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        credentialManager = CredentialManager.create(this)
        configureCookies()
        configureWebView()

        binding.swipe.setOnRefreshListener { webView.reload() }

        onBackPressedDispatcher.addCallback(this) {
            if (webView.canGoBack()) webView.goBack() else finish()
        }

        if (savedInstanceState != null) {
            webView.restoreState(savedInstanceState)
        } else {
            webView.loadUrl(BuildConfig.BASE_URL)
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        webView.saveState(outState)
    }

    private fun configureCookies() {
        CookieManager.getInstance().apply {
            setAcceptCookie(true)
            setAcceptThirdPartyCookies(webView, true)
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun configureWebView() {
        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            loadWithOverviewMode = true
            useWideViewPort = true
            mediaPlaybackRequiresUserGesture = false
            javaScriptCanOpenWindowsAutomatically = true
            setGeolocationEnabled(true)
            userAgentString = userAgentString + " AppBunker/" + BuildConfig.VERSION_NAME
        }

        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val url = request.url
                val host = url.host.orEmpty()
                if (!isSiteHost(host)) {
                    openExternally(url)
                    return true
                }
                // The site's Google button is a link to /auth/login — Google's OAuth cannot run in a
                // WebView, so intercept it and sign in natively instead.
                if (url.path == "/auth/login") {
                    val next = url.getQueryParameter("next") ?: "/"
                    startGoogleSignIn(next)
                    return true
                }
                return false
            }
        }

        webView.webChromeClient = object : WebChromeClient() {
            override fun onProgressChanged(view: WebView, newProgress: Int) {
                binding.progress.progress = newProgress
                binding.progress.visibility = if (newProgress in 1..99) android.view.View.VISIBLE
                    else android.view.View.GONE
                if (newProgress >= 100) binding.swipe.isRefreshing = false
            }

            override fun onGeolocationPermissionsShowPrompt(
                origin: String,
                callback: GeolocationPermissions.Callback,
            ) {
                ensurePermissions(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION)) { granted ->
                    callback.invoke(origin, granted, false)
                }
            }

            override fun onPermissionRequest(request: PermissionRequest) {
                val wantsAudio = request.resources.contains(PermissionRequest.RESOURCE_AUDIO_CAPTURE)
                if (!wantsAudio) {
                    request.deny()
                    return
                }
                ensurePermissions(arrayOf(Manifest.permission.RECORD_AUDIO)) { granted ->
                    if (granted) request.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))
                    else request.deny()
                }
            }
        }
    }

    /** True for appbunker.org and its subdomains, plus the emulator's host-loopback for local dev. */
    private fun isSiteHost(host: String): Boolean {
        val h = host.lowercase()
        return h == "appbunker.org" || h.endsWith(".appbunker.org") ||
            h == "10.0.2.2" || h == "localhost"
    }

    private fun openExternally(url: Uri) {
        try {
            CustomTabsIntent.Builder().build().launchUrl(this, url)
        } catch (_: ActivityNotFoundException) {
            try {
                startActivity(Intent(Intent.ACTION_VIEW, url))
            } catch (_: ActivityNotFoundException) {
                // Nothing can open it; ignore rather than crash.
            }
        }
    }

    private fun startGoogleSignIn(next: String) {
        val clientId = BuildConfig.GOOGLE_WEB_CLIENT_ID
        if (clientId.isBlank()) {
            Toast.makeText(this, R.string.signin_not_configured, Toast.LENGTH_LONG).show()
            return
        }
        val option = GetGoogleIdOption.Builder()
            .setServerClientId(clientId)
            .setFilterByAuthorizedAccounts(false)
            .setAutoSelectEnabled(false)
            .build()
        val request = GetCredentialRequest.Builder().addCredentialOption(option).build()

        lifecycleScope.launch {
            try {
                val response = credentialManager.getCredential(this@MainActivity, request)
                val credential = response.credential
                if (credential is androidx.credentials.CustomCredential &&
                    credential.type == GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL
                ) {
                    val token = GoogleIdTokenCredential.createFrom(credential.data).idToken
                    establishSession(token, next)
                } else {
                    Toast.makeText(this@MainActivity, R.string.signin_failed, Toast.LENGTH_SHORT).show()
                }
            } catch (e: GetCredentialException) {
                Toast.makeText(this@MainActivity, R.string.signin_failed, Toast.LENGTH_SHORT).show()
            }
        }
    }

    /**
     * Post the ID token to /auth/native from *inside* the page, so the session cookie is stored in
     * this WebView's cookie jar, then navigate to where the user was headed. JSONObject.quote makes
     * both values safe to drop into a JS string literal.
     */
    private fun establishSession(idToken: String, next: String) {
        val tokenLiteral = JSONObject.quote(idToken)
        val nextLiteral = JSONObject.quote(next.ifBlank { "/" })
        val js = """
            (function(){
              fetch('/auth/native', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                credentials: 'include',
                body: JSON.stringify({ id_token: $tokenLiteral })
              }).then(function(r){
                if (r.ok) { window.location.replace($nextLiteral); }
                else { r.text().then(function(t){ console.error('native auth failed', r.status, t); }); }
              }).catch(function(e){ console.error('native auth error', e); });
            })();
        """.trimIndent()
        webView.evaluateJavascript(js) {
            CookieManager.getInstance().flush()
        }
    }

    private fun ensurePermissions(permissions: Array<String>, onResult: (Boolean) -> Unit) {
        val allGranted = permissions.all {
            ContextCompat.checkSelfPermission(this, it) == PackageManager.PERMISSION_GRANTED
        }
        if (allGranted) {
            onResult(true)
            return
        }
        if (pendingPermission != null) {
            // Another prompt is already in flight; deny this one rather than clobber it.
            onResult(false)
            return
        }
        pendingPermission = onResult
        permissionLauncher.launch(permissions)
    }

    override fun onPause() {
        super.onPause()
        CookieManager.getInstance().flush()
    }
}
