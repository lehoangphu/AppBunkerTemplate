# Database requirements

Detailed database conventions moved from the former root `AGENTS.md`. Read before changing schemas, connections or persistence.

## Database

PostgreSQL 18 in both environments: installed natively on the development machine, and Azure
Database for PostgreSQL flexible server `your-database-server` in Azure.

- **Use a native install locally, not a container.** Install with
  `winget install -e --id PostgreSQL.PostgreSQL.18`, then create the `prototype` role and database
  that `.env.example` expects. README.md has the exact commands.
- **Never hardcode credentials.** `webapp/db.py` reads them from the environment, checking
  `DATABASE_URL`, then `AZURE_POSTGRESQL_CONNECTIONSTRING`, then
  `CUSTOMCONNSTR_AZURE_POSTGRESQL_CONNECTIONSTRING`. Azure supplies a `Key=Value;` string rather
  than a URL, so both shapes are parsed and `sslmode` defaults to `require`.
- Get a connection with `db.get_engine()`; it is a lazily created, pooled SQLAlchemy engine using
  psycopg 3 (`postgresql+psycopg`).

  ```python
  from sqlalchemy import text

  import db

  with db.get_engine().connect() as connection:
      rows = connection.execute(text("select 1")).all()
  ```

### Every app prefixes its tables with the app name

**All apps share the one database, so every table an app creates must start with its app name** —
the same name as its folder, URL path and blueprint. `webapp/translator/` owns
`translator_utterances`, `translator_presence` and `translator_partials`.

The prefix is what keeps apps' data from mixing and makes ownership obvious from the table name
alone. A bare table like `sessions` is wrong; it belongs as `<app_name>_sessions`.

The home launcher follows the same rule with the reserved `home_` prefix: `webapp/catalog.py` owns
`home_apps` and `home_app_opens` (see
[The home launcher and app catalog](#the-home-launcher-and-app-catalog)).

- Define tables in the app's own `schema.py`, on a `MetaData` owned by that app.
- Create them **lazily on first use** and cache the result, rather than at import time, so the app
  still starts and serves pages when the database is unreachable.
- Tolerate a concurrent creator — several workers can race on first request, so treat "already
  exists" as success.
- `db.check_connection()` powers `/health/db`, which returns 200 when the database is reachable
  and 503 otherwise. Use it to confirm a deployment can actually talk to the database.
- The Azure server allows connections through a single "Allow Azure services" firewall rule. If
  connectivity breaks after infrastructure changes, check the firewall rules first — an empty rule
  list blocks everything, even with a valid connection string.
- Keep the database dependency optional at import time. The app must still start and serve pages
  when the database is unreachable; only `/health/db` should fail.
- The engine sets a short `connect_timeout` and `statement_timeout`. Without them an unreachable
  server makes requests hang on the OS TCP timeout instead of failing fast — keep them in place.

\n