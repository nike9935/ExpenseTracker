# Progress checkpoint — 2026-12-02

## Delivered

- FastAPI API with Argon2 accounts, short-lived JWT access tokens, rotating/revocable refresh tokens, password change and SMTP-backed one-time reset flow, password-confirmed account deletion, API tokens (hashed, scoped, expiring), account/category/transaction CRUD, reports, CSV/PDF export, JSON backup/merge restore, sync push/pull, and user settings.
- Ownership checks are enforced in API lookups and references. Admin financial reads and administrative changes are recorded in audit logs; admin roles include super admin, admin, read-only admin, and user.
- PostgreSQL-compatible SQLAlchemy models use `NUMERIC(14,2)` for money. Alembic initial and upgrade revisions are present. SQLite remains the zero-setup local/test option; Compose provides PostgreSQL 16.
- Android Kotlin/Compose app with Room persistence, account/category/transaction management, transfers, date entry, local dashboard and search/filter, offline period reports (including custom dates and currency-separated totals), offline mutations, encrypted token storage, API-token create/list/revoke controls, refresh handling, sync workers, version conflict resolution, CSV/PDF/JSON exports, validated merge restore, configurable local backup intervals, and Google Drive app-folder backup/list/restore/disconnect controls.
- Next.js admin console provides protected sign-in, currency-separated platform metrics, user search/status/role management, and audited financial history and audit-log views.
- Environment setup is complete: JDK 17, Gradle wrapper 8.9, Android API 35 SDK/build tools, Node/npm, and Python test dependencies. Development build instructions and known platform workarounds are in `docs/ENVIRONMENT.md`.

## Verification completed

- Backend: `python -m pytest -q` — 14 passed. Two warnings originate from installed pytest/Starlette compatibility notices.
- Admin: production Next.js build succeeded; `npm audit --audit-level=moderate` reported 0 vulnerabilities.
- Android: `testDebugUnitTest assembleDebug assembleRelease` succeeded after the account deletion control was added. The debug APK installed and launched on the API 37 emulator (process observed running). Room tests cover persistence/minor units/tombstones, backup validation, and selected account currency/date behavior.
- Google Drive authorization, upload, listing, expiration, and restore have not been exercised with a real Google account. Google Cloud OAuth setup is required (Android client matching package ID and signing certificate; Drive API enabled).
- PostgreSQL service integration and a physical Android device run have not been exercised.

## Remaining limitations

- Password reset flow is implemented, but email delivery needs SMTP settings in `.env`. Android self-service deletion now requires password confirmation and removes the server account, local Room data, tokens, and scheduled local backup files. Backups exported by the user or stored in Google Drive are not removed automatically.
- Android settings still show India currency/financial-year defaults instead of exposing all server setting controls. Rich account editing, scheduled backup notifications, and full backup-history browsing need further work. The admin panel does not yet have automated UI/component tests.
- Scheduled local backup supports 6/12 hours, daily, weekly, and four-week intervals and retains up to ten internal app copies. Cloud scheduled backup is not configured; Drive backup is manual.
- Google Drive backup uses app-private appDataFolder storage (not a visible Drive folder). No Google OAuth client secret is hardcoded; Google Cloud configuration must be completed externally.
- Admin metrics expose currency-separated totals from the API; avoid interpreting cross-currency aggregate totals as a single currency.

## Next

Before production use, configure SMTP, Google OAuth, a real API hostname/TLS, and an Android signing key. Add the remaining mobile settings/reports/account-editing and backup notification/history controls, then run PostgreSQL integration and real-service sync/Drive checks.

