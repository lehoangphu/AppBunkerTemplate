# Host configuration and documentation mirror

Keep credentials in the ignored repository-root `.env`. A fresh clone does not copy another
instance’s settings and must not implicitly start services or workers.

Use `MASTERBUILDER_ENV_FILE` to choose a host environment file and `MASTERBUILDER_DOCS_DIR`
for an explicitly configured external documentation mirror. Keep changed app specifications
identical in that mirror when one is configured; otherwise the app-owned specification is canonical.
Do not assume source-project Windows drive letters, personal folders or service identifiers exist.

The queue URL is `MASTERBUILDER_PRODUCTION_URL`; obtain this deployment’s token from its owner.
Worker state and service names remain isolated per checkout. Reuse the existing Google sign-in,
PostgreSQL helpers and optional capabilities, exposing only non-secret capability status to clients.
