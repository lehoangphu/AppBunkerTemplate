# Meditation Timers — iOS

A thin native shell around the deployed [Timer](../../webapp/timer) web app, with the native glue a
browser cannot provide: **Sign in with Apple or Google into the site's shared session**, and a
**screen that stays awake while a chain runs**.

It does not re-implement the timer. Everything you see is `https://appbunker.org/timer` in a
`WKWebView`; this project exists for the three things that page cannot do for itself.

| | |
| - | - |
| Platform | iOS 16+, iPhone |
| Language | Swift 5.9, UIKit, no storyboards |
| Bundle id | `org.appbunker.timer` |
| Dependency | [GoogleSignIn-iOS](https://github.com/google/GoogleSignIn-iOS) 7.1+ via SPM; Apple AuthenticationServices |

## Why a native shell at all

**Google will not run its OAuth consent screen inside an embedded WebView.** It answers
`disallowed_useragent`, so the site's own "Sign in with Google" link — a plain navigation to
`/auth/login` — can never complete here. The shell intercepts that navigation, signs in natively,
and hands the resulting ID token to `POST /auth/native`, which sets the very same session cookie the
web flow sets. This is the same contract the Android app
([`../appbunker`](../appbunker)) uses; the backend endpoint is shared.

**The Screen Wake Lock API is not available in an embedded WebView.** `navigator.wakeLock` is
undefined here, so the page cannot hold the screen on and a countdown would be interrupted by the
display sleeping — for a timer, the one failure that actually matters. The page signals its intent
through a message handler and the shell holds `isIdleTimerDisabled` instead.

**An app with no audio session is silenced when backgrounded.** The bell at the end of a chain is
played by the page, so the shell claims an `AVAudioSession` in `.playback` at launch.

## Setup

### 1. Apple Developer account

In Certificates, Identifiers & Profiles, enable **Sign in with Apple** for the App ID
`org.appbunker.timer`. The Xcode target already declares the capability and presents Apple's official
authorization button. Keep `APPLE_CLIENT_ID=org.appbunker.timer` in `Config.xcconfig` and configure the
same audience on the server if you use a different bundle identifier.

### 2. Google Cloud Console

Create an **iOS** OAuth client (APIs & Services → Credentials → Create credentials → OAuth client ID
→ iOS) with bundle id `org.appbunker.timer`. It has **no client secret** — iOS clients are public.

You now have two client ids that both matter:

| Client | Used as | Where |
| ------ | ------- | ----- |
| **iOS** | `GOOGLE_IOS_CLIENT_ID` | this app's `Config.xcconfig`, and the backend's env |
| **Web** (the site's existing `GOOGLE_CLIENT_ID`) | `serverClientID` | this app's `Config.xcconfig` |

### 3. Backend

The backend must accept the audience this app's tokens carry. Set on the App Service and in the
repo-root `.env`:

```
GOOGLE_IOS_CLIENT_ID=<the iOS client id>
APPLE_CLIENT_ID=org.appbunker.timer
```

See [the audience note](#the-audience-trap) for why this is a set rather than one value, and
`webapp/auth.py::_native_audiences` for the implementation. Leaving it unset changes nothing for the
web and Android flows.

### 4. Build

The Xcode project is **generated**, not committed — a `.pbxproj` is unreviewable in a diff and
conflicts on every touch. The spec is [`project.yml`](project.yml).

```bash
brew install xcodegen          # once
cd mobileapp/timer
cp Config.xcconfig.example Config.xcconfig    # then fill in the three values
xcodegen generate
open Timer.xcodeproj
```

Xcode resolves the GoogleSignIn package on first open. Select a development team under
Signing & Capabilities, then run. The target includes the **Keychain Sharing** entitlement required by
GoogleSignIn to persist its credential. If a previous unsigned build reported `Could not sign in.
keychain error`, delete the app from the simulator (or erase that simulator) and run a normally signed
build from Xcode; do not use `CODE_SIGNING_ALLOWED=NO`.

> Without XcodeGen you can create an empty iOS App target in Xcode, add the `Timer/` sources, add
> GoogleSignIn via File → Add Package Dependencies, and copy the `info.properties` block from
> `project.yml` into the target's Info.plist. `project.yml` remains the source of truth for what the
> target needs.

## How sign-in works

```
tap "Sign in"  (a link to /auth/login in the page)
        │
        ▼  intercepted in decidePolicyFor — never allowed to navigate
   native Apple/Google choice sheet
        │
        ▼  Apple identity token or Google ID token
   verify the token on the backend
        │
        ▼  fetch('/auth/apple/native' or '/auth/native') inside the page
        │
        ▼  Set-Cookie lands in the WebView's own jar
   whole site is signed in, exactly as in a desktop browser
```

Three details are load-bearing:

- **The POST is made from inside the page, not from Swift.** A `URLSession` request would put the
  cookie in Swift's cookie store, where the WebView cannot see it, and the user would still appear
  signed out.
- **Signing out on the site also signs out natively.** `/auth/logout` is intercepted for that. Miss
  it and `restorePreviousSignIn()` re-establishes the session on the next launch — the user would be
  unable to log out at all.
- **Tokens are refreshed before hand-off.** A silently restored sign-in can hold an ID token minted
  days ago; the backend checks expiry, so an unrefreshed token fails as a 401 that looks like a
  broken credential and is really a stale one.

And two things the shell refuses to trust:

- **`next` is validated in Swift** (`AuthCoordinator.safeNext`), because it is handed to
  `window.location.replace` and the backend never sees it. Only a same-site absolute path is
  accepted — a scheme (`javascript:` *executes*), a protocol-relative `//host`, or anything not
  rooted at `/` falls back to reloading in place.
- **The restore waits for the first finished load.** Firing it when the view appears is a race: the
  view exists long before the document does, so the hand-off would inject its `fetch` into
  `about:blank` and vanish without an error.

### The audience trap

An ID token's `aud` names the OAuth client the sign-in was configured against — **not** always the
one your backend expects:

- with a `serverClientID` set (what this app does), it is the **web** client;
- without one, it is the **iOS** client.

Google's own instruction is to check that `aud` is *one of your app's client ids*. The backend
therefore accepts a set — the web id and, when configured, the iOS id — so either configuration
works and a token minted for anybody else's client is still refused. Pinning to a single id is what
produces a 401 that reads like a bad credential and is really a mismatched audience.

## What the shell adds, and what it does not

| Behaviour | Status |
| --------- | ------ |
| Native Sign in with Apple into the shared session | ✅ |
| Native Google Sign-In into the shared session | ✅ |
| Silent re-sign-in on launch | ✅ |
| Screen held awake while a chain runs | ✅ |
| Bell audible with the ring/silent switch on silent | ✅ (`.playback` session) |
| Pull to refresh, back/forward swipe | ✅ |
| Off-site links open in Safari | ✅ |
| **Ringing after iOS suspends a backgrounded app** | ❌ — see below |

**The honest limitation.** `UIBackgroundModes: audio` keeps the app alive while audio is *actually
playing*; it does not keep a silent app running to the end of a long countdown. A chain left in the
background with the screen locked may therefore be suspended before it rings. Solving that properly
means scheduling a `UNNotificationRequest` for the chain's end time, which needs the page to publish
that time over the bridge — a deliberate next step, not something to half-build. Until then the
screen is held awake while the app is in front, which covers the way a timer is normally used.

## Files

```
project.yml                     XcodeGen spec — the source of truth for the target
Config.xcconfig.example         client ids + base URL; copy to Config.xcconfig (git-ignored)
Timer/
  AppDelegate.swift             launch: Google config, audio session, scene wiring
  AppConfig.swift               Info.plist-backed configuration, allowed hosts
  TimerViewController.swift     the WebView, navigation policy, the wake-lock bridge
  AuthCoordinator.swift         native Apple/Google sign-in, token hand-offs
  Assets.xcassets/              launch background colour, app icon slot
```

## Related

- [`webapp/timer/timer.md`](../../webapp/timer/timer.md) — the web app this wraps
- [`webapp/auth.py`](../../webapp/auth.py) — `/auth/native` and the audience rule
- [`../appbunker`](../appbunker) — the Android shell, same sign-in contract
