# Implementation plan

- [x] Inspect workspace and available tools.
- [x] Initialize Git, monorepo directories, ignore rules, and environment template.
- [x] Implement backend foundation: auth, ownership-checked transaction CRUD, categories, accounts, decimal summary, audited admin financial access.
- [x] Add initial backend tests and Next.js admin sign-in/user financial-history UI.
- [x] Add Android Compose/Gradle scaffold.
- [ ] Complete backend account/category CRUD, transfers, advanced filters/reports, password management/reset, refresh/logout lifecycle, role permissions, API tokens, and Alembic migrations.
- [ ] Implement Android Room entities/DAOs, auth, data layer, transaction UX, settings, and secure credentials.
- [ ] Implement durable offline queue, sync, conflict resolution, connectivity state, and WorkManager scheduling.
- [ ] Implement CSV/PDF/JSON export, validated restore, scheduled local/cloud backups, Drive OAuth.
- [ ] Complete responsive admin metrics/user actions/reporting/audit UX and permissions.
- [ ] Add targeted backend, Android, and admin coverage; harden rate limits and production configuration.
- [ ] Build API, admin, Android APK; record artifacts and environment limitations.
