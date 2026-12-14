# Phase 7 — Independent weekly production delivery

## Architecture

The original EP724 delivery project remains unchanged. INI code is confined to intermodal_analytics/ and two separately named GitHub workflows. The production driver does not import, execute, modify or rely on the original downloader, converter, mailer, delivery state, or workflow. It reads the historical master only to initialize a new INI history. All computing occurs on GitHub-hosted runners.

The data-only orphan branch `ini-history` stores `ini_state/intermodal_history.csv`, `history_manifest.json`, raw portal exports by period end, package-validation records by report date, and delivery claims by report date. A new runner checks out the data branch into an isolated worktree. History is checksum-verified, backfilled consecutively, and committed only after report/package checks pass. Git pushes are normal non-force pushes; failure prevents email. No source workbook writes. No credentials, recipient addresses or SMTP payloads are stored in the state branch. Its contents are public.

The latest archived raw portal week is re-fetched and its required fields are compared before advancing history or regenerating an undelivered report. A detected revision stops execution for manual review. Older weeks are not automatically polled for revisions. Legacy CP/KCS remain separate, and the January 2027 reporting schema and Canadian geographic scope remain to be independently validated.

## Delivery

The standalone driver reuses the existing repository secret names SENDER_EMAIL, RECEIVER_EMAIL and APP_PASSWORD. SMTP_HOST and SMTP_PORT are optional (default smtp.mail.yahoo.com:465); STB_API_KEY is optional. No values are printed. SMTP acceptance confirms submission, not inbox receipt. The message has a distinct INI subject and date-specific Message-ID and attaches the validated Excel dashboard. No other recipients are added.

A durable per-date claim is committed before SMTP. After acceptance, a second commit marks the delivery sent. An already-sent date skips execution. If delivery is uncertain or a post-SMTP state write fails, the attempting claim stops automatic resends. Do not remove an attempting claim without checking the recipient's inbox and SMTP evidence. Record manual reconciliation separately; mark sent if accepted, or authorize a new attempt only after establishing the prior attempt did not deliver. This is conservative duplicate prevention, not a guarantee of exactly-once delivery.

The production workflow is intended for Wednesday and Thursday/Friday retries; manual dispatch may select a Friday and choose whether to email (default false). It fails closed on unpublished/incomplete reports, data revisions, or missing required fields. Retry windows do not silently substitute earlier weeks. GitHub schedule timing is best effort. Artifacts retain full generated reports for 90 days; the historical data branch is durable. No operational forecast, severe-event probability or model alarm notifications are approved: these remain labeled research.

## Observed live validation

Development run 49207216304 successfully retrieved the December 4, 2026 period (December 9 report date), 2,920 source records, from the STB portal using the independent API client. The original GitHub master ended December 2. All nine regression tests passed; six profiles, 168 test records (138 completed, 30 explicitly deferred), 14 editorial leads, and the 12-sheet seven-chart workbook passed package verification. The data-only branch was created successfully. The initial live test deliberately disabled SMTP.

Delivery run 49207335947 successfully regenerated the December 9 report from durable history, confirmed the latest source values had not changed, passed package verification, and received SMTP acceptance. The independent ledger records status sent. Repeat run 49207551643 passed and explicitly logged `Report already delivered; skip.` No duplicate message was attempted. The final workflow removes the development push trigger and uses cron `5 23 * * 3-5` (Wednesday through Friday at 23:05 UTC, 6:05 p.m. Eastern Standard Time / 7:05 p.m. Eastern Daylight Time). The first scheduled run is expected December 16, 2026, subject to GitHub scheduler behavior. A manual run defaults to no email. Production scheduling takes effect upon merging into main; subsequent schedule-triggered execution remains to be observed. The existing source pipeline and all original files are outside this project's change scope.
