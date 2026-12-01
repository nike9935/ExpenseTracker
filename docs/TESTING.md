# Testing and build status

## Backend

From `backend/`:

```powershell
python -m pytest -q
```

Latest run: **14 passed**. Coverage includes health, owner isolation and CRUD, Decimal summaries, refresh rotation/replay rejection, account transfers/balances, personal API-token scopes/revocation, idempotent sync/conflicts/retry deletion, password reset/deletion, admin authorization/audit/last-super-admin guard, JSON restore and CSV/PDF exports, settings/FY/trends, and currency-separated reports/admin totals.

Warnings: installed AnyIO/pytest compatibility alias and Starlette's httpx TestClient deprecation. PostgreSQL integration is not yet run; tests use isolated SQLite databases.

## Admin

From `admin/`:

```powershell
npm install
npm run build
npm audit --audit-level=moderate
```

Latest production build succeeded; audit found 0 vulnerabilities. Routes `/` and `/reset` were generated. Use `C:\Program Files\nodejs\npm.cmd` or refresh the shell PATH if `npm` is not found. Automated admin UI/component tests are not yet present.

## Android

From `android/`, with JDK 17 and Android SDK 35 installed:

```powershell
$env:JAVA_HOME='C:\Program Files\Eclipse Adoptium\jdk-17.0.21.10002-hotspot'
$env:JAVA_TOOL_OPTIONS='-Djdk.net.unixdomain.tmpdir=C:\Temp'
$env:ANDROID_HOME='D:\Android\AndroidSDK'
$env:ANDROID_SDK_ROOT=$env:ANDROID_HOME
.\gradlew.bat --no-daemon testDebugUnitTest assembleDebug assembleRelease
```

`testDebugUnitTest assembleDebug assembleRelease` succeeded after adding custom offline period reports and password-confirmed account deletion. Room tests cover persistence/minor-unit storage/tombstones, validated backup merge, and selected account currency/date. The debug APK installed and launched on the API 37 emulator; this was a launch smoke check, not an end-to-end account/sync/report interaction test. No live Google account/OAuth verification has been performed. Debug uses emulator API `http://10.0.2.2:8000/api/v1/`; release points at the documented placeholder `https://api.example.com/api/v1/` until configured.

Built files: `android/app/build/outputs/apk/debug/app-debug.apk` (15,316,226 bytes) and `android/app/build/outputs/apk/release/app-release-unsigned.apk` (8,945,822 bytes). Release APK is unsigned and not ready for store installation.

## Migrations

Run `alembic upgrade head` from `backend/` with `DATABASE_URL` set to the target database. Fresh SQLite migration was smoke-checked through revision `0003_password_resets` on 2026-12-02. Back up production data before schema upgrades.

## Not yet verified

- PostgreSQL/Compose startup and integration behavior.
- Real Android device installation, process-kill/reboot sync recovery, and Google Drive OAuth/restore flows.
- Cloud backup scheduling (manual Drive actions only).
- Public internet deployment, TLS termination, and production secret rotation.
