# Environment report

Observed 2026-12-02 on Windows 11 (PowerShell), workspace on D: with approximately 130 GB free.

| Tool | Availability |
| --- | --- |
| Git | 2.56.0.windows.4 |
| Python | 3.11.9 |
| Node.js | v24.22.3 |
| npm | Not on PATH; no npm CLI bundled in the visible Node runtime directory |
| Java / JDK | Not found |
| Gradle | Not found |
| Android SDK / adb / emulator | Not found on PATH |
| Docker | 29.7.2 |
| PostgreSQL / psql | Not found on PATH |
| Internet | Python package installation succeeded |

Python runtime already included FastAPI, SQLAlchemy, Alembic, Pydantic, PyJWT, Argon2, and httpx. Pytest was installed to execute the project's requested API checks. No Android/Node/PostgreSQL dependencies were installed blindly.
