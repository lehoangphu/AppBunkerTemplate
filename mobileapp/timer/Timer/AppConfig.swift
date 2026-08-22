import Foundation

/// Everything the app is configured with, read once from the bundle.
///
/// The values come from `Config.xcconfig` via `Info.plist` substitution rather than from source, so
/// pointing the app at another Google project or a local server is a config edit and not a code
/// change. Nothing here is secret: an OAuth client id is public by construction and the iOS client
/// has no secret at all.
enum AppConfig {

    /// The site the WebView opens. Falls back to the deployed Timer app so a misconfigured build
    /// still launches somewhere sensible instead of showing a blank screen.
    ///
    /// The scheme and host are re-checked rather than trusted: `//` starts a comment in an xcconfig,
    /// so a URL written plainly there truncates to `https:` — which `URL(string:)` happily accepts,
    /// producing a hostless URL that loads nothing and explains nothing.
    static let baseURL: URL = {
        let fallback = URL(string: "https://appbunker.org/timer")!
        guard let raw = string("TimerBaseURL"),
              let url = URL(string: raw),
              let scheme = url.scheme?.lowercased(),
              ["http", "https"].contains(scheme),
              url.host?.isEmpty == false
        else { return fallback }
        return url
    }()

    /// The iOS OAuth client id. `GIDSignIn` addresses the ID token to this client, which is why the
    /// backend has to accept it as an audience (`GOOGLE_IOS_CLIENT_ID`).
    static let iosClientID: String? = string("GIDClientID")

    /// The web OAuth client id, passed as `serverClientID`. This does **not** change the ID token's
    /// audience — it is what lets the sign-in also produce a server auth code for the backend.
    static let webClientID: String? = string("GIDServerClientID")

    /// True when sign-in can actually run. A build without an iOS client id still works as a plain
    /// browser onto the site; it just cannot complete a native sign-in, and says so.
    static var isSignInConfigured: Bool {
        guard let id = iosClientID else { return false }
        return !id.isEmpty && !id.hasPrefix("000000000000-")
    }

    /// Hosts the WebView will open in-app. Anything else is handed to Safari, so a link to another
    /// site cannot leave the user stranded inside a chromeless WebView with no address bar.
    static var allowedHosts: Set<String> {
        var hosts: Set<String> = ["appbunker.org", "www.appbunker.org"]
        if let host = baseURL.host?.lowercased() {
            hosts.insert(host)
        }
        return hosts
    }

    private static func string(_ key: String) -> String? {
        guard let value = Bundle.main.object(forInfoDictionaryKey: key) as? String else { return nil }
        let trimmed = value.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.isEmpty ? nil : trimmed
    }
}
