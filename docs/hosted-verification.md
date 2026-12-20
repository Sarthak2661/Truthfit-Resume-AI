# Deployment and verification checklist

## Before deploying

Keep production closed to real resumes during verification. Use an isolated staging database, Redis and two synthetic Supabase accounts. Do not run integration tests or cleanup against live customer records.

1. Back up the database, pause writes and drain old workers. Set `DATABASE_URL` to a PostgreSQL psycopg connection with verified TLS. Run `python -m alembic upgrade head` from the root. Check the version count against existing application history before resuming writes. The migration keeps original numbering and clears the legacy JSON field. A downgrade preserves version content but removes new journals, decisions, receipts and submission links. Restore a backup if you need those records.
2. Run `python -m scripts.verify_hosted_database` with the hosted connection explicitly exported. It checks TLS, the Alembic revision and RLS flags for the new tables using read-only queries. Use a trusted backend database role. The new tables enable PostgreSQL row-level security with no direct client policies. Keep application tables outside the public Data API or revoke client grants. Check that browser credentials cannot read these tables directly. Verify encrypted volumes and backups with the hosting provider.
3. Configure `SUPABASE_URL` and JWT audience, HTTPS origins, `TRUTHFIT_TRUSTED_HOSTS` (including the internal Compose hostname `api`), `TRUTHFIT_ALLOWED_ORIGINS` and a persistent private `TRUTHFIT_RETENTION_ENCRYPTION_KEY` containing 32 random bytes encoded with URL-safe base64. Keep a protected copy of the key. Loss makes previously saved notes and originals unreadable.
4. Set `REDIS_URL` to a private TLS Redis endpoint, `TRUTHFIT_ANALYSIS_QUEUE=rq` and `TRUTHFIT_RATE_LIMIT_BACKEND=redis`. Rebuild the worker and API together. Check the queue with a synthetic job. Verify the worker claims it once, and confirm a lost worker cannot overwrite a terminal result.
5. In staging, use both synthetic accounts to verify authorization. Check that account B cannot read, export, restore, search, associate, alter or delete account A's data. Check that removing an application erases its versions and journal. Remove a test account's data and check its master and quota records as well. Check rate limits and private response cache headers. Exercise the new production startup checks in a private staging environment before routing any public traffic.
6. Configure `TRUTHFIT_PRODUCTION_DATABASE_URL` in Actions only for the intended database. Recovery runs every ten minutes and retention runs daily at 02:23 UTC. Missing configuration fails explicitly. Use an isolated environment with an expired synthetic review and an overdue worker claim to verify the actual maintenance steps and resulting rows. Both maintenance scripts mutate the target database. An empty success or skipped job does not establish recovery.
7. After verifying the controls, set `TRUTHFIT_HOSTED_VERIFIED=true` for the verified environment and restart the API. The flag is an operator acknowledgment, not an automated attestation. Recheck after infrastructure changes. Monitor failures and test backup restoration.

## Containers

Compose uses externally provisioned PostgreSQL, Supabase and Redis. Keep the backend `.env` private. Supply the public frontend build variables in the environment where you run Compose. Use `NEXT_PUBLIC_TRUTHFIT_API_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` and the optional public hCaptcha site key. Never pass privileged keys as build arguments.

Run `docker compose config --quiet` and `docker compose build`. Apply migrations once with `docker compose --profile maintenance run --rm migrate` on the intended target. Start `docker compose up -d api worker web` after verification. Bindings default to loopback. Terminate HTTPS at a trusted proxy. The browser uses the public API URL and the web server uses the internal API service. Keep the web and API image builds in CI.

## Evidence and limitations

Track the tested revision, hosting environment, date, test account aliases, maintenance run links, redacted results and operator approval outside the repository. Never include credentials or real resumes. Local tests use synthetic fixtures. The production checks do not establish that a browser downloaded a file to disk or that a company received it.
