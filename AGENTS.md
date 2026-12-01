# Agent instructions

Keep backend ownership predicates server-side. Never return a user's records without filtering by authenticated user, except through explicitly authorized and audited administrator routes. Use Decimal/Numeric for monetary values. Do not claim Android offline/sync, cloud backup, API token, or migration support until implemented and verified. Update `docs/PROGRESS.md` and `docs/TESTING.md` as scope changes. Never commit `.env`, personal databases, credentials, or signing keys.
