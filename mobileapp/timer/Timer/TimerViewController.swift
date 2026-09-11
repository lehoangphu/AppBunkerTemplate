import UIKit
import WebKit

/// The whole app: a `WKWebView` onto the deployed Timer, plus the native glue a browser cannot give
/// it — native Apple/Google sign-in (`AuthCoordinator`) and a screen that stays awake while a chain runs.
final class TimerViewController: UIViewController {

    private var webView: WKWebView!
    private var progressView: UIProgressView!
    private var refreshControl: UIRefreshControl!
    private var auth: AuthCoordinator!
    private var progressObservation: NSKeyValueObservation?

    /// Guards the one-shot silent sign-in restore, which waits for the first finished load.
    private var hasAttemptedRestore = false

    /// Set while a chain is running so the screen does not sleep part-way through a countdown.
    /// Tracked as a property purely so it can be released in `viewDidDisappear` — an app that left
    /// `isIdleTimerDisabled` set on its way out would keep the user's screen awake for good.
    private var isHoldingScreenAwake = false {
        didSet {
            guard isHoldingScreenAwake != oldValue else { return }
            UIApplication.shared.isIdleTimerDisabled = isHoldingScreenAwake
        }
    }

    // MARK: Lifecycle

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .systemBackground
        buildWebView()
        buildProgressView()
        auth = AuthCoordinator(webView: webView, presenter: self)
        observeLifecycle()
        webView.load(URLRequest(url: AppConfig.baseURL))
    }

    override func viewDidDisappear(_ animated: Bool) {
        super.viewDidDisappear(animated)
        isHoldingScreenAwake = false
    }

    deinit {
        progressObservation?.invalidate()
    }

    /// The idle timer must not survive the app leaving the screen.
    ///
    /// A root view controller never receives `viewDidDisappear` when the app is backgrounded, so
    /// that alone would leave `isIdleTimerDisabled` set — the user's phone would simply stop
    /// sleeping, with nothing on screen to explain why. iOS clears the flag for a backgrounded app
    /// in practice, but relying on that is relying on an implementation detail; releasing it
    /// explicitly is cheap and the page re-acquires it on `visibilitychange` when the user returns.
    private func observeLifecycle() {
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(releaseScreenAwake),
            name: UIApplication.didEnterBackgroundNotification,
            object: nil
        )
    }

    @objc private func releaseScreenAwake() {
        isHoldingScreenAwake = false
    }

    /// The page draws its own dark/light styling from the site's tokens; match the status bar to it
    /// rather than forcing one, so the shell never disagrees with the content behind it.
    override var preferredStatusBarStyle: UIStatusBarStyle { .default }

    // MARK: Building the view

    private func buildWebView() {
        let controller = WKUserContentController()
        // A weak proxy, not `self`. `WKUserContentController` retains its message handlers, so
        // adding the view controller directly makes a cycle — controller → webView → configuration
        // → content controller → controller — that never deallocates. Removing it in `deinit` does
        // not help, because `deinit` is exactly what the cycle prevents.
        controller.add(ScriptMessageProxy(delegate: self), name: NativeBridge.name)

        let config = WKWebViewConfiguration()
        config.userContentController = controller
        // The default store is persistent, so the session cookie survives a relaunch and the user
        // stays signed in — the same expectation a browser sets.
        config.websiteDataStore = .default()
        // The bell and any spoken announcement must be able to start without a tap, or a chain that
        // ends while the user is looking at something else finishes silently.
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []

        webView = WKWebView(frame: .zero, configuration: config)
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.allowsBackForwardNavigationGestures = true
        webView.scrollView.contentInsetAdjustmentBehavior = .never
        webView.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(webView)

        // Pinned to the safe area, so the page never sits under the notch or the home indicator.
        NSLayoutConstraint.activate([
            webView.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor),
            webView.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor),
            webView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            webView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
        ])

        refreshControl = UIRefreshControl()
        refreshControl.addTarget(self, action: #selector(reload), for: .valueChanged)
        webView.scrollView.refreshControl = refreshControl
    }

    private func buildProgressView() {
        progressView = UIProgressView(progressViewStyle: .bar)
        progressView.translatesAutoresizingMaskIntoConstraints = false
        progressView.alpha = 0
        view.addSubview(progressView)
        NSLayoutConstraint.activate([
            progressView.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor),
            progressView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            progressView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
        ])

        progressObservation = webView.observe(\.estimatedProgress, options: [.new]) { [weak self] webView, _ in
            guard let self else { return }
            let progress = Float(webView.estimatedProgress)
            self.progressView.setProgress(progress, animated: true)
            let inFlight = progress > 0.01 && progress < 0.99
            UIView.animate(withDuration: 0.2) { self.progressView.alpha = inFlight ? 1 : 0 }
        }
    }

    @objc private func reload() {
        webView.reload()
    }

    // MARK: Errors

    /// A failed load in a chromeless WebView is a blank screen with no way out, so say what happened
    /// and offer the one action that helps.
    private func showLoadFailure(_ error: Error) {
        let nsError = error as NSError
        // Cancelled loads are normal (a redirect, or a second navigation starting).
        if nsError.domain == NSURLErrorDomain && nsError.code == NSURLErrorCancelled { return }

        let alert = UIAlertController(
            title: "Can't reach Timer",
            message: error.localizedDescription,
            preferredStyle: .alert
        )
        alert.addAction(UIAlertAction(title: "Try again", style: .default) { [weak self] _ in
            self?.webView.reload()
        })
        alert.addAction(UIAlertAction(title: "Cancel", style: .cancel))
        present(alert, animated: true)
    }
}

// MARK: - Navigation

extension TimerViewController: WKNavigationDelegate {

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        guard let url = navigationAction.request.url else {
            decisionHandler(.allow)
            return
        }

        // Only the main frame is policed. An iframe navigating to a third-party origin is ordinary
        // page behaviour, and treating it like a tapped link would throw the user out to Safari for
        // something they never clicked. `targetFrame == nil` means a new window, which is handled
        // here too because `createWebViewWith` only ever sees what we allow through.
        let isMainFrame = navigationAction.targetFrame?.isMainFrame ?? true
        guard isMainFrame else {
            decisionHandler(.allow)
            return
        }

        // Schemes the WebView cannot load itself. `about:` and `blob:` are the page's own business
        // and must stay in-process; handing them to `UIApplication.open` would cancel a legitimate
        // navigation and pop up nothing.
        let scheme = url.scheme?.lowercased() ?? ""
        if ["about", "blob", "data", "javascript"].contains(scheme) {
            decisionHandler(.allow)
            return
        }

        // Anything off-site opens in Safari: a WebView has no address bar, so a user who followed a
        // link away from the site would have no way to see where they were or get back.
        guard let host = url.host?.lowercased(), AppConfig.allowedHosts.contains(host) else {
            UIApplication.shared.open(url, options: [:], completionHandler: nil)
            decisionHandler(.cancel)
            return
        }

        switch url.path {
        case "/auth/login":
            // OAuth cannot run in a WebView; offer the native Google and Apple flows instead.
            let next = URLComponents(url: url, resolvingAgainstBaseURL: false)?
                .queryItems?.first(where: { $0.name == "next" })?.value
            auth.presentSignInChoices(next: next ?? AppConfig.baseURL.path)
            decisionHandler(.cancel)

        case "/auth/logout":
            // Let the site clear its own session, and drop the native credential too, so the next
            // launch does not silently restore the session the user just ended.
            auth.signOutNatively()
            decisionHandler(.allow)

        default:
            decisionHandler(.allow)
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        refreshControl.endRefreshing()
        // Restore the sign-in only once a real document exists.
        //
        // Doing this from `viewDidAppear` was a race: the view appears long before the page loads,
        // so a fast keychain restore would inject its `fetch` into `about:blank` and the hand-off
        // would vanish with no error anywhere. Waiting for the first finished load also means the
        // cookie it sets lands on a page that can use it.
        if !hasAttemptedRestore {
            hasAttemptedRestore = true
            auth.restorePreviousSignIn()
        }
    }

    /// The web content process can be killed under memory pressure, taking the page — and any
    /// wake-lock the page was holding — with it. Reload rather than leave a white screen.
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        isHoldingScreenAwake = false
        webView.reload()
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        refreshControl.endRefreshing()
        showLoadFailure(error)
    }

    func webView(
        _ webView: WKWebView,
        didFailProvisionalNavigation navigation: WKNavigation!,
        withError error: Error
    ) {
        refreshControl.endRefreshing()
        showLoadFailure(error)
    }
}

// MARK: - Page-opened windows

extension TimerViewController: WKUIDelegate {

    /// `target="_blank"` has nowhere to go in a single-WebView app; load it in place when it is ours
    /// and hand it to Safari when it is not, rather than silently dropping the tap.
    func webView(
        _ webView: WKWebView,
        createWebViewWith configuration: WKWebViewConfiguration,
        for navigationAction: WKNavigationAction,
        windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        guard let url = navigationAction.request.url else { return nil }
        if let host = url.host?.lowercased(), AppConfig.allowedHosts.contains(host) {
            webView.load(navigationAction.request)
        } else {
            UIApplication.shared.open(url)
        }
        return nil
    }
}

// MARK: - The page-to-shell bridge

enum NativeBridge {
    static let name = "timerNative"
}

/// Breaks the retain cycle `WKUserContentController` would otherwise create by holding its message
/// handler strongly. The real handler is referenced weakly, so the view controller can deallocate.
final class ScriptMessageProxy: NSObject, WKScriptMessageHandler {

    private weak var delegate: WKScriptMessageHandler?

    init(delegate: WKScriptMessageHandler) {
        self.delegate = delegate
    }

    func userContentController(
        _ userContentController: WKUserContentController,
        didReceive message: WKScriptMessage
    ) {
        delegate?.userContentController(userContentController, didReceive: message)
    }
}

extension TimerViewController: WKScriptMessageHandler {

    /// Messages from `timer.js`. Today there is exactly one: hold the screen awake while a chain is
    /// running.
    ///
    /// This is the reason the shell is worth having for a timer. The Screen Wake Lock API is not
    /// available inside an embedded WebView, so `navigator.wakeLock` is undefined here and the page
    /// cannot keep the screen on by itself — a countdown would be interrupted by the display
    /// sleeping. The page signals its intent instead, and the shell holds the real thing.
    func userContentController(
        _ userContentController: WKUserContentController,
        didReceive message: WKScriptMessage
    ) {
        guard message.name == NativeBridge.name,
              let body = message.body as? [String: Any],
              let type = body["type"] as? String else { return }

        switch type {
        case "wakeLock":
            isHoldingScreenAwake = (body["on"] as? Bool) ?? false
        default:
            break   // Unknown message from a newer page: ignore rather than crash.
        }
    }
}
