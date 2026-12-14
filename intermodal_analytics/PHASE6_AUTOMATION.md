# Phase 6 — Independent GitHub Actions research workflow

## Architecture and separation

This project is independent of the existing EP724 data-delivery project. All new Python files are in intermodal_analytics/. The only new workflow is .github/workflows/ini_research.yml. It does not import, modify or execute the original downloader, converter, email program, existing workflow, or delivery state. It reads EP724 Master.xlsx as a historical seed, writes to a new runner-temporary directory, and verifies the source checksum and clean Git working tree before uploading artifacts. It has read-only repository permissions, separate concurrency, and no mail, schedule, data-branch writes, or publication steps. Runs on a GitHub-hosted runner, not on Dorothy's local environment.

## Run modes

- **snapshot** (default): no portal access; extract the seed, reproduce statistical research, and generate reports. The development-branch push trigger is restricted to changes to the new workflow file and always uses snapshot mode. This is an integration check, not a recurring job.
- **live**: manual dispatch only; retrieve every consecutive Friday missing after the historical seed, through the specified Friday or the Friday before the latest Wednesday in Eastern time. Optional STB_API_KEY is passed only for manual live mode. A not-yet-published week or invalid response fails the run. A target already in the seed adds no new data; it does not prove a live API connection. Manual workflow dispatch requires the workflow to exist on the default branch.

The new refresh_history.py independently maps 12 source fields for six current carriers, using CSXT for CSX. It validates the API export count, requested Friday, uniqueness of observation keys, required finite nonnegative numeric values, and positive denominators. It calculates totals from originated/received components; they are not independently reported portal totals. It preserves the legacy CP and KCS history without extending or merging those series. The existing Phase 1 seed handles quarantined volume mismatches and missing data. No missing week after the seed is silently skipped or filled.

Each successful run archives its history CSV, fetched raw JSON snapshots, source hashes, statistical JSON, Excel workbook, HTML and CSV reports, and validation manifest for 90 days in GitHub Actions artifacts. Artifacts are subject to the access policy of this public repository; do not treat reporting leads as confidential. History is rebuilt from the read-only seed and subsequent portal observations on each run; artifacts are not a permanent canonical history store. A durable independent history and explicit historical revision policy are still Phase 7 requirements. Source data already in the seed is not silently revised.

## Local verification

December 9, 2026 source snapshot: offline reconstruction produced an identical CSV hash (40e51179431c4887824866e7acdd64c0779fdcf7a89479fa8a3afe454b234543). Four offline unit tests passed, including a two-week synthetic backfill, invalid-field/duplicate/mixed-date rejection, and fail-closed behavior. The complete local statistical run produced 168 test records (138 completed, 30 deferred, zero calculation errors), six profiles, 14 reporting leads and an Excel workbook with 12 sheets and seven charts. The portable exporter uses XlsxWriter 3.2.9 rather than the optional artifact_tool adapter. The uploaded refresh, export and unit test Python files match the local tested blobs.

The research engine still uses its exploratory evaluation methodology. At the beginning of a calendar year, some tests may be deferred due to the current-year sample-size requirement. Experimental forecasts, alarms and probabilities remain research-only. The October 24 BNSF event and UP comparison window are configured for research, not causal attribution.

## Release gate

A live portal backfill from a prior seed and an observed successful GitHub-hosted run are required before recurring execution or email delivery. Verify January 2027 reporting definitions, geographic scope, revision handling, and independent source history storage. No merge to main, scheduled workflow, email, or changes to existing project files are authorized in this milestone.
