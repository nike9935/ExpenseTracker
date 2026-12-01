# Architecture

```text
Android Compose UI → ViewModel → Repository → Room (local source of truth)
                                      ↓ WorkManager sync
                         FastAPI /api/v1 → SQLAlchemy → PostgreSQL
Next.js admin console ────────────────┘
Android → Google Identity authorization → Drive REST appDataFolder (backup only)
```

The Android application persists user actions in Room and reflects local data immediately. Pending transactions, tombstones, client IDs, server versions, and conflict payloads survive restarts. WorkManager pushes queued changes and pulls server pages when connectivity is available. Conflicts remain visible until the user chooses the local or server version. Token refresh is performed through the API authenticator; access/refresh credentials are encrypted with Android Keystore-backed AES-GCM before DataStore persistence.

The API authenticates users and applies owner predicates to user data and referenced records. Admin routes use a database role check; read-only admins cannot mutate. Financial access and administrative mutations are audited. SQLAlchemy models are SQLite-testable and PostgreSQL-compatible; currency amounts use `NUMERIC(14,2)` and Python `Decimal`.

Drive integration requests Google's `drive.appdata` scope and stores versioned JSON backup files in the user's hidden app-specific folder. The access token is used for REST requests and is not persisted by this app; users can revoke access. Drive backups remain manual; scheduled local backup is a separate WorkManager job with selectable intervals.

## Entities

Backend: users/settings, refresh tokens, personal API tokens, categories, accounts, transactions, and audit records. Android Room: transactions, categories, and accounts, with local sync state and tombstones. Alembic provides an initial schema revision and a conditional upgrade revision.

## Boundaries and limitations

The mobile client never connects directly to PostgreSQL. Release API URL is a placeholder until deployment. Password reset delivery, full editable mobile settings, advanced custom-period offline reporting, background Drive scheduling, and live Google OAuth have not been verified or completed. There is no production signing key in the repository.
