# NEXUS operational security runbook

Release gates: protected beta only until durable hosting, encrypted database connection, production recovery, actual model evaluation and independent security review are verified.

## Monitoring
- Use Render dashboard events and request/error metrics. Review the GitHub backend verification workflow for each release.
- Health endpoint must report the deployed version and 200. A 503 indicates storage failure; do not accept writes or onboard customers during an incident.
- Investigate persistent 5xx, unexpected latency, deployment failures, and abnormal authentication or rate-limit events.
- Never collect request bodies, credentials, source code or customer reports in telemetry.
- Free instances sleep; do not use artificial keep-alive traffic. A daily external health check is not an uptime SLA.

## Incident response
1. Record timestamp, deployment commit, error class and affected workspace (never bearer tokens).
2. Restrict or suspend access if data isolation is suspected to be compromised; preserve relevant logs privately.
3. Revoke affected workspace token by removing its digest from NEXUS_WORKSPACE_HASHES; rotate owner token if necessary.
4. Restore last verified release or recover into a new database. Never overwrite the sole original database.
5. Verify auth, data boundaries and backup integrity before restoring service; document and communicate confirmed impact.

## Recovery
CI tests SQLite backup API and PostgreSQL schema dump/restore on synthetic fixtures. Production backups must be encrypted, access-controlled, stored off-instance and tested independently. Define retention, RPO/RTO and customer deletion policies before launch. Render free PostgreSQL expires and lacks managed backups; not suitable for production.

## Workspace provisioning
Set NEXUS_WORKSPACE_HASHES to a JSON mapping of approved stable workspace identifiers to SHA-256 digests of cryptographically random 32+ byte bearer tokens. Share each raw token privately; never commit it. Existing owner token remains separate. No self-registration or per-user role management. SQLite files or PostgreSQL schemas are separate per workspace; PostgreSQL connections require TLS in hosted mode. PostgreSQL app role has access to configured schemas, so independent security review and least-privilege database roles remain required. Switching from SQLite to PostgreSQL starts a new empty workspace; export or migrate existing data separately, do not silently switch production storage.
