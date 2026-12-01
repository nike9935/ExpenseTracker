# Architecture

## Current design

```text
Android Compose scaffold (not connected)
              │ planned HTTPS REST
Next.js admin console ── FastAPI /api/v1 ── SQLAlchemy ── SQLite local / PostgreSQL deployment
```

Backend owns identity, authorization, and online records. User-owned categories, accounts, and transactions include `user_id`; transaction updates and lookups use both record ID and authenticated owner. Administrative access uses a distinct `is_admin` claim derived from the database and a server-side permission check. Viewing a user's financial history creates an audit row.

Money is stored in SQL `NUMERIC(14,2)` and summarized as Python `Decimal`. Transaction deletes use a timestamp tombstone. Categories are archived to retain transaction references. Transaction versions increment on updates.

## Current data entities

`users`, `refresh_tokens`, `categories`, `accounts`, `transactions`, and `audit_logs`. SQLAlchemy creates these tables on startup for the current development checkpoint. Alembic migration scripts are not yet authored; production schema migration is a remaining task.

## Planned offline design

Room will be the Android UI source of truth. Local writes will append idempotent operations with client mutation IDs; WorkManager will submit queued changes and apply versioned server updates. Conflicts need explicit resolution and should be tested before the sync feature is considered complete.

## Limitations

Refresh tokens are hashed in the database and rotated once, but sessions lack device metadata and a dedicated token-family compromise policy. Password reset/change, rate limiting, transfer ledger semantics, API personal tokens, comprehensive admin roles, and production deployment hardening remain unimplemented.
