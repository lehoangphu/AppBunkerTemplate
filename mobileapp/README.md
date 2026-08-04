# mobileapp

Native mobile apps for the platform. The web apps live under [`../webapp/`](../webapp); mobile apps
live here. Each app gets its own folder, `mobileapp/<app_name>/`, owning everything it needs
(project files, source, resources, its own `README.md`). Nothing app-specific sits at this level.

Mobile apps are **thin native shells around the deployed website** — they do not re-implement app
logic. Their job is the native glue a browser cannot provide: install to the home screen, native
Google Sign-In (Google blocks OAuth in embedded WebViews), and brokering device permissions
(microphone, location) to the site's apps.

Where a mobile app needs the backend to grow a capability (for example, a native-token login
endpoint), that change is made in `webapp/` and documented there; the mobile app depends on it but
does not fork it.

## Apps

| App | Folder | Platform | What it is |
| --- | ------ | -------- | ---------- |
| **AppBunker** | [`appbunker/`](appbunker) | Android (Kotlin) | WebView onto `www.appbunker.org` with native Google Sign-In into the site's shared session. |
