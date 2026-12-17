# NEXUS AI v0.8.1 — Render beta deployment

Isolated deployment source for Avinash Dubey's repository intelligence project. This branch is separate from the portfolio website.

Protected cloud beta: local hybrid retrieval, specialist review modules, bounded public GitHub import, change proposals, approval and export. Local CLI tools support authorized private repository import, draft PR creation and trusted Python tests. Hosted customer-code execution and repository writes remain disabled.

## Hosted operation

Use the Dockerfile and one worker. Set NEXUS_HOSTED=1 and a randomly generated NEXUS_ACCESS_TOKEN (at least 32 characters) in Render environment variables, never in source. Render's external hostname is accepted automatically. Keep NEXUS_ALLOW_REMOTE_AI=0 unless model usage and data processing are explicitly approved.

Free-tier storage is ephemeral: snapshots and reports may disappear on restart or redeploy. Use public or synthetic source only, export important reports, and keep the token private. This is not multi-tenant production hosting.

Health endpoint: /health. Protected APIs require a bearer token.

Public static demo: https://the999-avinash.github.io/portfolio/assets/nexus-ai/index.html

## Release verification

The readiness endpoint checks SQLite connectivity. `/config` exposes only public deployment capabilities, never credentials. The hosted dashboard disables unavailable model options and provides a public demo link. CI runs the protected workspace lifecycle, Docker build, dependency audit and public endpoint smoke check. Inspect actual Actions results before declaring checks passed.

## Security release gate

This is a protected single-workspace beta, not a multi-tenant production service. The application requires a bearer token, rejects invalid hostnames, bounds authenticated requests, limits concurrency and rate, sets hash-based CSP and HSTS, and suppresses validation input echo. CI checks authentication, headers, request bounds, invalid import URLs, approval and deletion. Remote AI is disabled on the hosted service. Synthetic CI tests cover workspace isolation and backup recovery, but no external penetration test, permanent hosted storage, or production recovery drill has been verified; do not onboard untrusted customers until these gates are satisfied.

## Candidate launch controls

Invite-only isolated workspaces and optional PostgreSQL storage. See [operations and recovery runbook](docs/operations.md). SQLite remains the default; no automatic production data migration. Model reports use exact-citation validation; live adversarial model evaluation remains unverified.

## Requirements-driven patch proposals

Index exact LF source files ending in a newline. Existing snapshots must be re-indexed to populate exact originals. `/fixes` accepts a requirement, acceptance criteria and up to three exact replacement edits (one per file), or optional configured remote model proposals. Source is never modified or executed. Python AST checks are syntax-only; acceptance tests remain unverified. Approval gates `/reviews/{id}/patch`. Compare original SHA-256 before applying. `/usage` tracks attempted reviews/fixes per UTC month; deletion does not reset the quota. Operator-configured limits are not billing or public signup. Failed fix attempts after reservation also count. No commercial subscriptions activated.

## Account and subscription development

Registration is disabled by default. When enabled, new accounts need owner approval; password hashes use salted scrypt, sessions expire after 24 hours, and suspension revokes sessions. Each account has a separate workspace. Plans are operator-granted entitlements, not financial subscriptions. A plan request cannot unlock paid limits. Cancellation downgrades to free immediately. No funds are collected, no merchant integration is enabled. Production account enablement requires persistent PostgreSQL, email verification, recovery, abuse controls, billing reconciliation and independent security review.

## Local approved patch application

Export approved report JSON, then run `python -m nexus.apply_patch report.json --repo /path/to/clean/repository` for a dry-run including exact hashes. Add `--apply` to modify only the declared files. No project code is executed, no commit or push is performed. Review git diff and run trusted project tests before committing. The hosted API never invokes this tool.

## Test payment adapter and native iOS client

`nexus/test_billing.py` is an offline-tested Razorpay test-mode adapter, not an exposed billing endpoint. It refuses live credentials, supports test subscription creation and scheduled cancellation, and verifies raw webhook signatures. Durable deduplication, authenticated provider reconciliation, account mapping, checkout consent, refunds and real entitlement activation are still required. The adapter is not called by the hosted service. See `ios/README.md` for the SwiftUI starter. The local patch CLI never runs untrusted customer code. CI only executes developer-controlled fixtures.

## Workspace interface

The dashboard uses separate Projects, Code review, Change proposals and Settings views, a responsive layout, real project and allowance indicators, and a hosted CSP-compatible browser lifecycle test. Credentials stay in memory and clearing a token resets the report and workspace state. No feature access or billing configuration is changed by the redesign.

## Local GitHub workflow

Private imports are supported only via an explicit local CLI with a repository-scoped credential; the hosted importer remains public-only. Use `NEXUS_GITHUB_TOKEN` in your local environment (never commit it). `python -m nexus.github_local import owner/repo --db nexus.sqlite3` imports an immutable revision. Run Nexus locally against that same database, propose a fix and export the approved JSON. `python -m nexus.github_local draft-pr owner/repo --base main --report report.json` dry-runs repository, source and candidate hashes. Add `--publish` and type the exact repository name to create a new branch and draft PR, never merge or overwrite base. Actual GitHub calls require a token scoped to the intended repository with Contents and Pull requests permissions; CI mocks those calls. Source from private repositories stays local unless explicitly sent to a configured model. No customer code execution is enabled on the hosted server. A developer-owned synthetic fixture demonstrates a failing test followed by a passing test after an approved fix.

## Email verification and password recovery

Hosted account activation additionally requires operator-supplied NEXUS_SMTP_HOST, NEXUS_SMTP_FROM, NEXUS_SMTP_USER and NEXUS_SMTP_PASSWORD for SMTP over TLS (port 465). Request email verification after registration; owner approval is blocked until verification succeeds. Single-use hashed codes expire in 15 minutes, and successful password reset revokes all sessions. Account existence is not disclosed in the send response. Actual mail delivery remains unverified; test callbacks are used in CI. No credentials are configured by this change.

## Local test runner

Use `python -m nexus.local_runner --report approved.json --repo /path/to/clean/repo --image sha256:...` with a trusted, locally available Python image ID. It verifies hashes, stages only bounded tracked text source in a temporary directory, runs Python `unittest` with network disabled, read-only mount, non-root user and resource limits, and does not modify the checkout. It deliberately does not install dependencies or accept arbitrary commands. Docker is not a security boundary for hostile multi-tenant code; use only repositories you trust on a machine you control. No hosted execution endpoint exists. CI executes only its developer-authored fixture.

## Sandbox payment reconciliation

`nexus/billing_ledger.py` binds explicitly created test subscriptions to a registered account, verifies signed notifications, deduplicates event IDs and body hashes, and retrieves current status from the sandbox provider before recording it. It never grants entitlements or collects real payments; no public webhook or checkout is enabled. CI uses synthetic provider responses. Real merchant setup, verified live billing, refunds, tax/compliance and payment-to-entitlement reconciliation remain commercial launch gates.

## Offline repair from examples

`POST /fixes/examples` and the Change proposals screen accept a Python file, unique top-level function and 3–8 distinct bounded integer input/output examples. Supports only one plain return with a binary operator (+, -, *, //, %), with argument names or integer literals. A restricted interpreter computes sample results; it does not run source code. The original must fail at least one example, and exactly one alternative operator must match every example. No proposal is produced for unsupported or ambiguous inputs. Approval and hash-verified patch export remain required. This is not general automatic bug fixing or proof of correctness. Remote embedding-only searches now also reserve monthly allowance.

### Demo with two similar functions

Index this file as `math.py` with a final newline.

```python
def subtract(a,b):
    return a-b

def add(a,b):
    return a-b
```

In Change proposals, choose Repair from examples and select `add`. Enter (2, 3) → 5, (4, 1) → 5 and (-1, 1) → 0. Check that only the second return changes to `return a + b`. The original snapshot stays unchanged. The selected definition must be a unique source anchor within the 8,000-character edit limit. Use manual editing for comments inside the arithmetic expression.

## Generate regression tests locally

Export the approved example repair as `nexus-review.json`. With Python 3.11+ in the NEXUS source directory, use an existing tests directory inside a separate, trusted project.

```sh
python -m nexus.generate_tests nexus-review.json ../demo/tests/test_nexus.py
```

The generator writes a **new** unittest file and never imports the target. It accepts one standalone Python file with simple ASCII paths and 3–8 bounded examples from an approved arithmetic repair. Review the output and use a trusted report. A checksum detects changes but cannot authenticate a report. Running the generated test loads the target module and executes its top-level statements. Use only trusted projects in an isolated environment. Package-relative imports are outside this example.

For a synthetic demo, save the two-function example as `../demo/calculator.py` and index that file by name. Run `python -B ../demo/tests/test_nexus.py` before and after correcting the second return. Expect the first run to fail and the second to pass. Add independent cases beyond the supplied examples.
