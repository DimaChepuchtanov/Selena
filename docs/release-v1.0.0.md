# Release v1.0.0 — audit and acceptance

Baseline: dev 2f28c9525838b6447864b0766aa4d630e96f83c8; 109 backend and 29 frontend tests; all five CI jobs passed. Review performed on release branch; do not merge without acceptance.

Architecture: React SPA -> same-origin Nginx -> Django/Gunicorn -> PostgreSQL. Browser cookies/session + CSRF. Identity roles enforce permissions in backend. Catalog and media feed cart; cart snapshots current price/stock; checkout signed quote and transaction lock reserve stock for 24 h; order lifecycle requires manual seller confirmation/payment; worker expires reservations, sends outbox messages and checks active shipments. Telegram/VK ingress verifies callback secrets and order ownership. Manual carrier registration; CDEK public adapter opt-in, Post API deferred.

Audit changes: explicit production admin creation without predictable credentials; registration conflict handled; dev test seed passwords passed into db-init; manual Post tracking no longer displays unavailable refresh or schedules pointless queries; duplicate tracking number does not re-notify; host Nginx auth/reg rate limit example; production env/doc covers bot and checkout flags. Existing VPS CI extended by disposable browser acceptance (no new docker-smoke job). No production data or real tokens used. 

Release gates:
- Build, migrations (fresh and existing catalog migration), backend dev/prod, dependency audit, React tests/build, VPS production-image browser test.
- Before public release: actual TLS/domain, real seller administrator, payment details, Telegram commands/webhook callback_query and VK message_new, test real private messages, verify CDEK success JSON on owned parcel or leave it disabled, Russian Post manual only.
- Backup PostgreSQL and media, test restore on separate volume, document rollback before migration. Never use down -v on live stack.
- Verify privacy policy/consent text and seller identity/terms/returns with operator; no legal assessment or public deployment performed. No real email confirmation/password reset currently implemented; plan account recovery and stronger auth throttling. No verified live load test or penetration test. Host Nginx IP limit must actually be applied, and is not a distributed brute-force defense.
- CI uses HTTP loopback, synthetic messenger link; real bot transport and carrier response mocked in unit tests. Browser covers one main purchase path, not every page at every resolution.
- No production admin from dev test accounts; review existing accounts if importing a database. Keep ORDER_CHECKOUT_ENABLED=0 until live acceptance.

First real Chromium run revealed CSRF 403 on registration from http://example.test:8080: container Nginx stripped the port from Host. Preserve the incoming Host (Django validates ALLOWED_HOSTS) and rerun. No CSRF bypass or wildcard trusted origins.
