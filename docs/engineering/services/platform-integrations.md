# Platform service integrations

Detailed email, speech, maps, credentials and media-storage requirements moved from the former root `AGENTS.md`.

## Third-party service credentials

Apps that call an Azure service follow the same shape as the Translator's Speech integration:

- Name variables `AZURE_<SERVICE>_KEY` / `AZURE_<SERVICE>_REGION`, read them **server-side only**,
  and set them both in the repo-root `.env` and as App Service app settings
  (`az webapp config appsettings set`). Never commit them and never inline them in a template.
- **Never send a service key to the browser.** Expose a small endpoint that mints a short-lived
  token instead, and let the client refresh it on a timer.
- Expose a `…/config` endpoint returning an `enabled` flag plus non-secret settings, and have the
  page degrade to an explanatory empty state when it is false. An app missing its credentials must
  never break the page or the rest of the site.

## Feedback media storage

The shared feedback widget stores private media in Azure Blob account `your-storage-account` (West US 3, resource group `your-resource-group`) and container `feedback-media`. Runtime configuration uses `AZURE_BLOB_STORAGE_CONNECTION_STRING` (secret), `AZURE_BLOB_STORAGE_ACCOUNT=your-storage-account`, `AZURE_BLOB_STORAGE_CONTAINER=feedback-media` and `FEEDBACK_MEDIA_RETENTION_DAYS=30`. GitHub Issue delivery uses the server-side `GITHUB_APP_ID`, `GITHUB_APP_INSTALLATION_ID` and `GITHUB_APP_PRIVATE_KEY` settings; the GitHub App is installed only for `example-owner/feedback-repo` with Issues read/write and Metadata read-only permissions. The container is private and its lifecycle policy deletes objects after 30 days; reviewer routes require an existing AppBunker platform-admin session.
\n

## Google Maps browser integration

Meet Map (`webapp/location_share/`) uses a dedicated **publishable browser identifier**, `GOOGLE_MAPS_BROWSER_KEY`, for the Maps JavaScript API. Unlike server-side service secrets, this provider-specific identifier necessarily appears in the SDK request. It must be a separate Google key restricted to **Maps JavaScript API** and allowed website referrers (`https://appbunker.org/*`, plus explicitly approved development origins). Never reuse `GOOGLE_CLIENT_SECRET`, an Azure service key or a Google server API key. Keep its configured value outside source control, in the root `.env` and App Service settings. Other apps and existing HERE credentials remain unchanged.

The Google Cloud project must enable Maps JavaScript API and billing. Without this browser configuration, sharing/approval remain available and authorized locations can open via official Google Maps URLs, while the embedded map clearly reports that setup is pending. Do not use another project's public sample key or a prototype-only demo key in production.

References: https://developers.google.com/maps/documentation/javascript/get-api-key and https://developers.google.com/maps/api-security-best-practices
