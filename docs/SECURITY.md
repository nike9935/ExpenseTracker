# Security notes

- Passwords use Argon2 hashes; API responses omit password hashes.
- API access JWTs are short-lived and signed with `JWT_SECRET`; override the development fallback with a high-entropy secret before exposure.
- Refresh JWTs are stored only as UUID5-derived digests and rotated. Logout revokes all stored refresh records for that account. Use TLS in production.
- Owner-scoped lookup predicates prevent ordinary users from reading or modifying another user's records by changing IDs.
- Admin endpoints require a database-backed administrator account and financial history access is audited.
- Never put secrets in source control. Use environment variables / a secret manager; `.env` is ignored.

## Security work still required

Add login and registration throttling, password reset/change and recovery protections, strong production secret enforcement, refresh reuse/session-family response, API token hashing/scopes/expiry, admin roles and granular permissions, audited exports and user mutations, HTTPS deployment policy, dependency scanning, backup encryption, and security-focused tests. Do not expose the default local CORS/API config to public traffic.
