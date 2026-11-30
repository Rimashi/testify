# v3.4 — Security / pre-production hardening

- Public group payload reduced to registration-only fields.
- In-process rate limiting for login, registration and Yandex sync.
- CSP, clickjacking protection, nosniff, Referrer/Permissions Policy and production HSTS.
- Production startup refuses insecure cookies/default secrets.
- Excel Formula Injection protection for student names in XLSX sync.
- Yandex OAuth state bound to both the logged-in Testify account and a browser HttpOnly nonce.
- Revocable database sessions replace long-lived authentication JWTs; only token hashes are stored.
- New Alembic revision `0004_server_side_sessions`.
- Teacher test filters get a compact mobile grid plus title search.
- Added security regression tests.
