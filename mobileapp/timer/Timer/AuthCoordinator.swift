import UIKit
import WebKit
import GoogleSignIn
import OSLog

/// Native Google Sign-In, stitched into the site's existing shared Flask session.
///
/// Why this exists at all: Google refuses to run its OAuth consent screen inside an embedded
/// WebView (it answers `disallowed_useragent`), so the site's own "Sign in with Google" link — a
/// plain navigation to `/auth/login` — can never complete in this app. The shell intercepts that
/// navigation, signs in natively, and hands the resulting OpenID Connect ID token to the backend's
/// `POST /auth/native`, which sets exactly the same session cookie the web callback sets.
///
/// **The hand-off is done from inside the page, not from Swift.** A `URLSession` POST would put the
/// `Set-Cookie` in Swift's cookie store, where the WebView cannot see it; running `fetch` inside the
/// WebView puts it in *that* jar, so every app on the origin is instantly signed in — exactly as it
/// is in a desktop browser. This mirrors what the Android shell does, for the same reason.
///
/// **The audience trap.** The ID token's `aud` is the client the sign-in was configured against:
/// with a `serverClientID` set it is the **web** client, without one it is the **iOS** client. A
/// backend pinned to a single id therefore rejects whichever build does not match, with a 401 that
/// reads like a bad credential and is really a mismatched audience. Google's own rule is to accept
/// *one of your app's client ids*, and the backend does exactly that — see
/// `webapp/auth.py::_native_audiences`. This app sets `serverClientID`, so in practice the token is
/// addressed to the web client; both are accepted so a build without one still works.
///
/// **Threading.** Every entry point is called from the main thread — the navigation delegate, the
/// view lifecycle, and Google's own completion handlers — and the class touches UIKit throughout. It
/// is deliberately not marked `@MainActor`: the SDK's completions are untyped closures, and
/// annotating the class would make calling back into it an isolation error under strict concurrency
/// without making it any safer than it already is.
final class AuthCoordinator {

    private static let logger = Logger(subsystem: "org.appbunker.timer", category: "authentication")
    private unowned let webView: WKWebView
    private unowned let presenter: UIViewController

    init(webView: WKWebView, presenter: UIViewController) {
        self.webView = webView
        self.presenter = presenter
    }

    // MARK: Sign in

    /// Run the native sign-in and, on success, establish the web session and go to `next`.
    func signIn(next: String) {
        guard AppConfig.isSignInConfigured else {
            report(
                "Sign-in is not configured in this build.",
                detail: "Set GOOGLE_IOS_CLIENT_ID in Config.xcconfig."
            )
            return
        }
        GIDSignIn.sharedInstance.signIn(withPresenting: presenter) { [weak self] result, error in
            guard let self else { return }
            if let error {
                // A cancellation is a choice, not a fault — say nothing.
                if !Self.isCancellation(error) {
                    let nsError = error as NSError
                    Self.logger.error(
                        "Google sign-in failed: domain=\(nsError.domain, privacy: .public) code=\(nsError.code)"
                    )
                    self.report("Could not sign in.", detail: Self.errorDetail(error))
                }
                return
            }
            guard let user = result?.user else {
                self.report("Google did not return an account.", detail: nil)
                return
            }
            self.handOff(user: user, next: next, announceFailure: true)
        }
    }

    /// Re-establish a session silently at launch when the user has signed in before.
    ///
    /// This is the difference between "a browser that happens to be an app" and something that feels
    /// native: the account is remembered, so the second launch is already signed in.
    ///
    /// It deliberately does nothing when there is no previous Google sign-in, and `signOut()` clears
    /// that state — otherwise signing out on the web would be undone by the next launch, which is a
    /// worse bug than never restoring at all.
    ///
    /// Silent by design: this runs unprompted at launch, so a failure here must not raise an alert
    /// over a page the user did not ask to sign in on. They can still tap the site's own button.
    func restorePreviousSignIn() {
        guard AppConfig.isSignInConfigured else { return }
        guard GIDSignIn.sharedInstance.hasPreviousSignIn() else { return }
        GIDSignIn.sharedInstance.restorePreviousSignIn { [weak self] user, error in
            guard let self, error == nil, let user else {
                if let error {
                    let nsError = error as NSError
                    Self.logger.error(
                        "Google restore failed: domain=\(nsError.domain, privacy: .public) code=\(nsError.code)"
                    )
                }
                return
            }
            // No `next`: the page the user is on stays put. This only refreshes the cookie.
            self.handOff(user: user, next: nil, announceFailure: false)
        }
    }

    /// Refresh the tokens if they have aged out, then hand the ID token to the backend.
    ///
    /// The refresh is not optional. A restored sign-in can carry an ID token minted hours or days
    /// ago, and the backend verifies expiry through Google's tokeninfo — so skipping this makes
    /// "signed in yesterday" fail with a 401 that looks like a broken credential and is really just
    /// a stale one. Google's own backend-auth sample refreshes before reading `idToken` for exactly
    /// this reason.
    private func handOff(user: GIDGoogleUser, next: String?, announceFailure: Bool) {
        user.refreshTokensIfNeeded { [weak self] refreshed, error in
            guard let self else { return }
            // Fall back to the token we already hold: it may still be valid, and a failed refresh
            // is not itself a reason to abandon the sign-in.
            let token = (refreshed ?? user).idToken?.tokenString
            guard let token else {
                if announceFailure {
                    self.report(
                        "Google did not return an ID token.",
                        detail: error?.localizedDescription
                    )
                }
                return
            }
            self.establishSession(idToken: token, next: next, announceFailure: announceFailure)
        }
    }

    /// Drop the native Google credential.
    ///
    /// Called when the user signs out on the site. Without it the web session would end while the
    /// native credential survived, and `restorePreviousSignIn()` would sign them straight back in on
    /// the next launch — the user would be unable to log out at all.
    func signOutNatively() {
        GIDSignIn.sharedInstance.signOut()
    }

    // MARK: Cancellation

    /// Whether an error is just the user backing out of the sign-in sheet.
    ///
    /// Matched on the domain and raw code rather than on a Swift enum case. The SDK declares these
    /// with `NS_ERROR_ENUM`, whose Swift spelling has changed across versions (and differs between
    /// the generated enum and the C constants), so naming a case is the one part of this file most
    /// likely to stop compiling on a version bump. The domain and the numeric code are the stable
    /// contract — they are what the SDK actually puts in the `NSError`.
    private static let signInErrorDomain = "com.google.GIDSignIn"
    private static let cancelledCode = -5

    private static func isCancellation(_ error: Error) -> Bool {
        let nsError = error as NSError
        return nsError.domain == signInErrorDomain && nsError.code == cancelledCode
    }

    // MARK: The hand-off

    private func establishSession(idToken: String, next: String?, announceFailure: Bool) {
        guard let tokenLiteral = jsStringLiteral(idToken) else { return }
        // `next` is validated here and nowhere else. The claim that the backend checks it was wrong:
        // `/auth/native` never receives it — it is handed straight to `window.location.replace`, so
        // an unvalidated value from `/auth/login?next=javascript:…` would be *executed*. Only a
        // same-site absolute path is allowed through, which is the same rule `_safe_next` applies on
        // the server for the web flow.
        let navigate: String
        if let safe = Self.safeNext(next), let nextLiteral = jsStringLiteral(safe) {
            navigate = "window.location.replace(\(nextLiteral));"
        } else {
            navigate = "window.location.reload();"
        }

        let js = """
        const r = await fetch('/auth/native', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({ id_token: \(tokenLiteral) })
        });
        if (!r.ok) { return 'HTTP ' + r.status + ' ' + (await r.text()).slice(0, 200); }
        \(navigate)
        return null;
        """
        // `callAsyncJavaScript` rather than `evaluateJavaScript`, so a refusal comes *back*. The
        // failure this catches is the audience mismatch described above: it answers 401, the page
        // stays signed out, and with a fire-and-forget script the only trace would be a console line
        // nobody is attached to — an app that silently will not sign in and never says why.
        webView.callAsyncJavaScript(
            js,
            arguments: [:],
            in: nil,
            in: .page
        ) { [weak self] result in
            guard let self, announceFailure else { return }
            switch result {
            case .success(let value):
                if let detail = value as? String {
                    self.report("The site rejected the sign-in.", detail: detail)
                }
            case .failure(let error):
                self.report("Could not complete the sign-in.", detail: error.localizedDescription)
            }
        }
    }

    /// A same-site path that is safe to hand to `window.location.replace`, or `nil`.
    ///
    /// Mirrors the server's `_safe_next`. Three things are refused, and each is a real way out of
    /// the site: a scheme (`javascript:` executes, `https:` leaves), a protocol-relative `//host`
    /// (which is a different origin despite looking like a path), and anything not rooted at `/`.
    static func safeNext(_ raw: String?) -> String? {
        guard let raw, raw.hasPrefix("/"), !raw.hasPrefix("//") else { return nil }
        // A URL that parses with a scheme or a host is not a bare path, whatever it looks like.
        if let parsed = URLComponents(string: raw), parsed.scheme != nil || parsed.host != nil {
            return nil
        }
        return raw
    }

    /// A JSON-encoded string is also a valid JavaScript string literal, so this is a safe way to
    /// interpolate a token into a script. Hand-rolled escaping is how injection bugs are written.
    private func jsStringLiteral(_ value: String) -> String? {
        guard let data = try? JSONSerialization.data(withJSONObject: [value], options: []),
              let array = String(data: data, encoding: .utf8) else { return nil }
        return String(array.dropFirst().dropLast())   // ["..."] -> "..."
    }

    private func report(_ message: String, detail: String?) {
        let alert = UIAlertController(
            title: message,
            message: detail,
            preferredStyle: .alert
        )
        alert.addAction(UIAlertAction(title: "OK", style: .default))
        presenter.present(alert, animated: true)
    }

    private static func errorDetail(_ error: Error) -> String {
        let nsError = error as NSError
        return "\(error.localizedDescription) (\(nsError.domain) \(nsError.code))"
    }
}
