# Native app shells

Native shells for future apps belong under `mobileapp/<app_name>/`. They should remain thin
wrappers around a deployed web app, providing only platform capabilities such as installation,
native sign-in, and device permissions. The web app and its shared services live under `../webapp/`.

Create a native shell only when a new product app needs it, and keep its own project files and
README inside the app folder.
