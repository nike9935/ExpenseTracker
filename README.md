# Expense Tracker

An offline-first personal finance system monorepo. The current checkpoint contains a FastAPI backend foundation with user-scoped transactions, categories, accounts, decimal summaries, refresh-token rotation, administrator financial-history endpoints, and a Next.js admin console scaffold. The Android directory contains a Compose project scaffold only; transaction storage and offline sync are not implemented yet.

## Run the API locally

Python 3.11+ is required. In PowerShell:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
$env:JWT_SECRET = (python -c "import secrets; print(secrets.token_urlsafe(48))")
uvicorn app.main:app --reload
```

The default local database is SQLite. To use PostgreSQL, set `DATABASE_URL` to a PostgreSQL SQLAlchemy URL (for example `postgresql+psycopg://expense:expense@localhost:5432/expense`). `docker compose up -d db` starts the local PostgreSQL service.

Create an administrator with a unique password (16+ characters):

```powershell
$env:ADMIN_EMAIL = "admin@example.com"
$env:ADMIN_PASSWORD = "use-a-long-unique-password"
python scripts/create_admin.py
```

## Admin console

Install Node.js with npm, then run `cd admin; npm install; npm run dev`. Configure `NEXT_PUBLIC_API_URL` if the API is not at `http://localhost:8000/api/v1`. Sign in using the provisioned administrator account. API authorization remains enforced on the server.

## Android

Open `android/` in Android Studio with JDK 17 and Android SDK 35. The current Android code is a visual Compose shell only and is not yet connected to the API or local persistence. Use the backend OpenAPI page at `/api/v1/openapi.json` and Swagger UI at `/docs`.

See `docs/PROGRESS.md` for verified scope and next steps. Never use the development JWT fallback in production; supply a high-entropy secret and terminate TLS at a trusted HTTPS endpoint.
