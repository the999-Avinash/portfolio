# NEXUS AI v0.4.1 — Render beta deployment

Isolated deployment source for Avinash Dubey's repository intelligence project. This branch is separate from the portfolio website.

Single-workspace, read-only beta: local hybrid retrieval, specialist review modules, bounded public GitHub import, approval and JSON export. No arbitrary execution or repository writes.

## Hosted operation

Use the Dockerfile and one worker. Set NEXUS_HOSTED=1 and a randomly generated NEXUS_ACCESS_TOKEN (at least 32 characters) in Render environment variables, never in source. Render's external hostname is accepted automatically. Keep NEXUS_ALLOW_REMOTE_AI=0 unless model usage and data processing are explicitly approved.

Free-tier storage is ephemeral: snapshots and reports may disappear on restart or redeploy. Use public or synthetic source only, export important reports, and keep the token private. This is not multi-tenant production hosting.

Health endpoint: /health. Protected APIs require a bearer token.

Public static demo: https://the999-avinash.github.io/portfolio/assets/nexus-ai/index.html

## Release verification

The readiness endpoint checks SQLite connectivity. `/config` exposes only public deployment capabilities, never credentials. The hosted dashboard disables unavailable model options and provides a public demo link. CI runs the protected workspace lifecycle, Docker build, dependency audit and public endpoint smoke check. Inspect actual Actions results before declaring checks passed.
