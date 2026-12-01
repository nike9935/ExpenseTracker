# Testing and build status

## Executed

From `backend/`: `python -m pytest -q` — 3 passed. Cases cover health, registration, cross-user transaction isolation, CRUD, and Decimal summary arithmetic.

## Not yet run

- Alembic migration tests (migration scripts are not implemented).
- PostgreSQL integration tests (local service not started).
- Next.js build or UI checks (npm is unavailable).
- Android Gradle build or emulator checks (JDK/SDK/Gradle are unavailable).
- Sync, backup, API-token, transfer, admin permissions/audit breadth, and security tests (features incomplete).

Warnings on the initial pytest run: PyJWT used the development fallback key, which is intentionally too short for production; set `JWT_SECRET` to 32+ random bytes. Starlette TestClient also reported an httpx deprecation notice.
## Development services

Copy `.env.example` to `.env` for local configuration and replace `JWT_SECRET` with a generated 32+ byte secret. The backend reads `DATABASE_URL` and `JWT_SECRET`. The admin console reads `NEXT_PUBLIC_API_URL`. The Android app will need a configurable API base URL when its network layer is implemented. Google OAuth client configuration is not implemented yet.
