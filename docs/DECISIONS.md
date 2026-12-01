# Decisions

- Use SQLAlchemy 2 with PostgreSQL-compatible column types; retain SQLite as a zero-setup local default.
- Use UUID strings for globally unique record identifiers.
- Use Argon2 through argon2-cffi for password hashing and PyJWT for short-lived bearer tokens.
- Use owner-filtered query predicates at the API boundary; validate referenced records against that same owner.
- Keep deleted transactions as tombstones and archive categories to avoid dangling references.
- Represent currency amounts using Decimal / NUMERIC(14,2), never binary float.
- Bootstrap the first administrator through an explicit local script, not a public registration flag.
- Treat Android as incomplete until Room is authoritative and offline writes survive process restarts.
