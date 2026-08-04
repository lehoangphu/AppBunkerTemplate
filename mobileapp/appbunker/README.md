# AppBunker — Android app

A native Android wrapper around **https://www.appbunker.org**. It loads the site's home launcher in
a full-screen WebView and adds the one thing a WebView cannot do on its own: **native Google
Sign-In** wired into the site's existing shared session.

This is the first app under `mobileapp/`; see [`../README.md`](../README.md) for the folder
convention.

## Why native sign-in (the whole point of this app)

Google **refuses to run its OAuth consent screen inside an embedded WebView** — it returns
`disallowed_useragent`. The website's "Sign in with Google" button is a plain link to `/auth/login`,
so inside a naive WebView wrapper it would dead-end at that error and nobody could sign in.

AppBunker fixes it end to end:

1. `MainActivity` intercepts navigations to `/auth/login` in `shouldOverrideUrlLoading`.
2. Instead of loading Google's page, it runs **Credential Manager** with `GetGoogleIdOption`, using
   the site's **Web** OAuth client id as the `serverClientId`. The user picks an account natively.
3. The returned OpenID Connect **ID token** is POSTed to the backend endpoint
   **`POST /auth/native`** (added to `webapp/auth.py`), which verifies it (audience ==
   `GOOGLE_CLIENT_ID`, Google issuer, verified email) and sets the same `session["user"]` the web
   callback sets.
4. The POST is issued by a `fetch()` **injected into the page**, so the `Set-Cookie` lands in *this
   WebView's* cookie jar. Every app on the site is now logged in through the one shared session
   cookie, exactly as in a desktop browser.

Sign-out needs nothing special: the site's logout link clears the session cookie in the WebView.

## Project layout

```
appbunker/
  settings.gradle.kts, build.gradle.kts   Gradle (Kotlin DSL) + version catalog (gradle/libs.versions.toml)
  gradle.properties                        default googleWebClientId (blank) + baseUrl
  local.properties.example                 copy to local.properties, fill in your client id
  app/
    build.gradle.kts                       reads config -> BuildConfig.GOOGLE_WEB_CLIENT_ID / BASE_URL
    src/main/AndroidManifest.xml           INTERNET + mic/location (for the site's apps)
    src/main/java/org/appbunker/app/MainActivity.kt   WebView + Credential Manager + cookie hand-off
    src/main/res/                          layout, theme, adaptive launcher icon (vector, no PNGs)
```

- `applicationId` / namespace: **`org.appbunker.app`**
- `minSdk` 26, `target`/`compileSdk` 35, Kotlin, view binding.

## Configure Google sign-in

> **The single most confusing part:** you create **two** OAuth clients, but the app's code only ever
> uses the **Web** one. The Android client holds no id you paste anywhere — it exists purely so
> Google Play Services will *authorise this app* (by package name + signing fingerprint) to mint ID
> tokens. Miss it and sign-in fails with a generic "no credential available" error.

Everything below happens in the **same Google Cloud project** the website already uses for
`GOOGLE_CLIENT_ID`. Console: <https://console.cloud.google.com/apis/credentials>.

### Step 1 — get your app's signing fingerprint (SHA-1)

Google ties the Android client to your signing certificate. From the project folder:

```powershell
cd mobileapp\appbunker
.\gradlew.bat signingReport
```

Look for the `debug` variant's `SHA1:` line. Equivalently, straight from the keystore:

```powershell
keytool -list -v -alias androiddebugkey -keystore $env:USERPROFILE\.android\debug.keystore -storepass android -keypass android
```

The debug keystore is generated per machine, so **every developer has a different SHA-1** — each one
must be added to the Android client. Do the same for your **release** keystore before shipping (and
if you publish through Google Play, add the SHA-1 from **Play Console → Setup → App signing** too,
because Play re-signs your upload).

### Step 2 — create the Android OAuth client

**Credentials → Create Credentials → OAuth client ID → Application type: Android**

| Field | Value |
| ----- | ----- |
| Name | `AppBunker Android` (anything) |
| Package name | `org.appbunker.app` |
| SHA-1 certificate fingerprint | the value from Step 1 |

There is **no client secret** and **no redirect URI** for an Android client, and you never copy its
id into the project. Adding one SHA-1 per machine/keystore to this same client is fine.

### Step 3 — reuse the existing Web client

The site's existing **Web application** client (the one behind `GOOGLE_CLIENT_ID` in the repo-root
`.env`) is used unchanged. Copy its client id — it looks like
`1234567890-abcdefg.apps.googleusercontent.com`.

**No new redirect URI is required.** Native sign-in uses Credential Manager, not a browser redirect,
so the `/auth/callback` URIs already registered for the website are all that client needs. `/auth/native`
is a plain POST and is never a redirect target.

### Step 4 — check the OAuth consent screen

Under **APIs & Services → OAuth consent screen**, confirm the `email`, `profile` and `openid` scopes
are present (they already are, for the website). If the app is in **Testing** publishing status, add
each Google account you'll sign in with under **Test users**, or sign-in is refused.

### Step 5 — put the Web client id into the build

```powershell
cd mobileapp\appbunker
Copy-Item local.properties.example local.properties   # if you don't have one yet
```

Then set it in `local.properties` (git-ignored — **never commit a real value**):

```properties
sdk.dir=C\:\\Android\\Sdk
appbunker.googleWebClientId=1234567890-abcdefg.apps.googleusercontent.com
```

Or pass it per-build without a file:

```powershell
.\gradlew.bat assembleDebug -Pappbunker.googleWebClientId=1234567890-abcdefg.apps.googleusercontent.com
```

It reaches the app as `BuildConfig.GOOGLE_WEB_CLIENT_ID`. Left blank, the app still builds and runs
as a plain WebView — tapping sign-in just shows a toast.

### Step 6 — the backend

Nothing to configure. `POST /auth/native` is already in `webapp/auth.py` and reuses the existing
`GOOGLE_CLIENT_ID` as the audience it validates against — **no new env var, no new secret**. With
Google unconfigured it returns `503`, like the rest of `/auth/*`.

The audiences must line up, and they do by construction: the app asks Google for a token whose
audience is the **Web** client id, and the backend checks the token's `aud` equals `GOOGLE_CLIENT_ID`
— the same value.

### Troubleshooting

| Symptom | Cause |
| ------- | ----- |
| "Sign-in was cancelled or failed" immediately, no account picker | Android client missing, or its package name / SHA-1 doesn't match this build. Re-check Step 1–2. |
| Toast "Native Google sign-in isn't configured" | `appbunker.googleWebClientId` is blank — Step 5. |
| Account picker appears, then `/auth/native` returns **401** | Token audience ≠ server's `GOOGLE_CLIENT_ID`. You used the *Android* client id instead of the *Web* one in Step 5. |
| `/auth/native` returns **503** | The server has no `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` set. |
| Sign-in works but the site still shows signed-out | Cookies blocked. `CookieManager.setAcceptCookie(true)` is set; check you aren't on a cleartext `http://` origin where the `Secure` cookie is dropped. |
| Works on your machine, not a colleague's | Their debug keystore has a different SHA-1 — add it to the Android client. |

## Build & run

The Gradle wrapper is committed, so you need only a **JDK 17** and the **Android SDK**
(platform 35 + build-tools 35.0.0). Android Studio (Ladybug or newer) provides both — just open the
`mobileapp/appbunker/` folder and press Run.

From the command line:

```powershell
cd mobileapp\appbunker
.\gradlew.bat assembleDebug     # -> app\build\outputs\apk\debug\app-debug.apk
.\gradlew.bat installDebug      # to a connected device/emulator
```

`local.properties` must contain `sdk.dir` pointing at your SDK (Android Studio writes it for you):

```properties
sdk.dir=C\:\\Android\\Sdk
```

### Toolchain from scratch, without Android Studio

These are the exact steps used to produce the first build on a machine with neither installed:

```powershell
# 1. JDK 17
winget install -e --id Microsoft.OpenJDK.17 --accept-source-agreements --accept-package-agreements --silent

# 2. Android SDK command-line tools -> C:\Android\Sdk\cmdline-tools\latest
Invoke-WebRequest "https://dl.google.com/android/repository/commandlinetools-win-11076708_latest.zip" -OutFile "$env:TEMP\cmdline-tools.zip"
Expand-Archive "$env:TEMP\cmdline-tools.zip" "$env:TEMP\cmdline-extract" -Force
New-Item -ItemType Directory -Force "C:\Android\Sdk\cmdline-tools" | Out-Null
Move-Item "$env:TEMP\cmdline-extract\cmdline-tools" "C:\Android\Sdk\cmdline-tools\latest"

# 3. Platform + build tools (accept licences first)
$env:JAVA_HOME = "C:\Program Files\Microsoft\jdk-17.0.20.8-hotspot"
$env:ANDROID_HOME = "C:\Android\Sdk"
$env:PATH = "$env:JAVA_HOME\bin;$env:PATH"
$sdkm = "C:\Android\Sdk\cmdline-tools\latest\bin\sdkmanager.bat"
"y`ny`ny`ny`ny`ny`ny`n" | & $sdkm --licenses
& $sdkm "platform-tools" "platforms;android-35" "build-tools;35.0.0"
```

`JAVA_HOME` and `ANDROID_HOME` must be set in the shell that runs `gradlew` (or set `sdk.dir` in
`local.properties`, which the build reads instead).

### Installing the APK on a phone

Copy `app-debug.apk` to the device and open it (allow "install unknown apps" for your file manager),
or over USB with debugging enabled:

```powershell
C:\Android\Sdk\platform-tools\adb.exe install -r app-debug.apk
```

### Release build

The debug APK is signed with the shared debug key and is for testing only. For a release build,
create a keystore, add a `signingConfigs` block to `app/build.gradle.kts` reading credentials from
`local.properties` or environment variables (**never commit them**), register that keystore's SHA-1
against the Android OAuth client, then:

```powershell
.\gradlew.bat assembleRelease
```

### Local backend testing

Run the Flask app (`webapp/`) on your host, then point the app at it via the emulator's host
loopback:

```properties
appbunker.baseUrl=http://10.0.2.2:8000
```

`usesCleartextTraffic` is `false`, so for plain-HTTP local testing either use HTTPS or add a debug
network-security-config exception. Production (`https://www.appbunker.org`) needs neither.

## Notes

- **Back button** walks WebView history, then exits.
- **Pull-to-refresh** reloads the current page; a top progress bar tracks loads.
- **External links** (any non-`appbunker.org` host) open in a Chrome Custom Tab, not the WebView —
  this is also what keeps any stray Google OAuth navigation out of the WebView.
- **Microphone & location** prompts from the site's apps (Translator, Vietnamese, LegalRally) are
  brokered to Android runtime permissions by the `WebChromeClient`.
