import UIKit
import AVFoundation
import GoogleSignIn

@main
final class AppDelegate: UIResponder, UIApplicationDelegate {

    func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil
    ) -> Bool {
        configureGoogleSignIn()
        configureAudioSession()
        return true
    }

    /// Google Sign-In reads its client id from `Info.plist` (`GIDClientID`), but the server client
    /// id has to be supplied in code, so the configuration is built explicitly here. Doing it at
    /// launch means `restorePreviousSignIn` can run before the first screen appears.
    private func configureGoogleSignIn() {
        guard let clientID = AppConfig.iosClientID else { return }
        GIDSignIn.sharedInstance.configuration = GIDConfiguration(
            clientID: clientID,
            serverClientID: AppConfig.webClientID
        )
    }

    /// The bell at the end of a chain is played by the web page, and an app that has not claimed an
    /// audio session is silenced the moment it leaves the foreground — so a timer would finish
    /// without a sound, which is the one thing a timer must not do.
    ///
    /// `.playback` also means the bell is heard when the ring/silent switch is set to silent. That is
    /// deliberate and is what people expect of a timer: an alarm you cannot hear is not an alarm.
    private func configureAudioSession() {
        do {
            try AVAudioSession.sharedInstance().setCategory(.playback, mode: .default, options: [])
            try AVAudioSession.sharedInstance().setActive(true)
        } catch {
            // Non-fatal: the app still runs and rings in the foreground.
            NSLog("Timer: could not configure the audio session: \(error.localizedDescription)")
        }
    }

    // MARK: Google's redirect back into the app

    func application(
        _ app: UIApplication,
        open url: URL,
        options: [UIApplication.OpenURLOptionsKey: Any] = [:]
    ) -> Bool {
        GIDSignIn.sharedInstance.handle(url)
    }

    // MARK: Scene

    func application(
        _ application: UIApplication,
        configurationForConnecting connectingSceneSession: UISceneSession,
        options: UIScene.ConnectionOptions
    ) -> UISceneConfiguration {
        let config = UISceneConfiguration(name: "Default", sessionRole: connectingSceneSession.role)
        config.delegateClass = SceneDelegate.self
        return config
    }
}

final class SceneDelegate: UIResponder, UIWindowSceneDelegate {

    var window: UIWindow?

    func scene(
        _ scene: UIScene,
        willConnectTo session: UISceneSession,
        options connectionOptions: UIScene.ConnectionOptions
    ) {
        guard let windowScene = scene as? UIWindowScene else { return }
        let window = UIWindow(windowScene: windowScene)
        window.rootViewController = TimerViewController()
        window.makeKeyAndVisible()
        self.window = window
    }

    /// Google can also return through the scene API depending on how the sign-in was presented.
    func scene(_ scene: UIScene, openURLContexts URLContexts: Set<UIOpenURLContext>) {
        guard let url = URLContexts.first?.url else { return }
        GIDSignIn.sharedInstance.handle(url)
    }
}
