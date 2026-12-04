# EP724 legacy workbook pipeline

Use a **private** GitHub repository. Upload this directory including `.github/workflows/ep724.yml` and the supplied unchanged baseline workbook, renamed `EP724 Master.xlsx`. Enable Actions and allow the workflow to push changes to the default branch. Add repository secrets `SENDER_EMAIL`, `RECEIVER_EMAIL`, `APP_PASSWORD` (same values as EIA workflow); optionally add `STB_API_KEY`. Do not commit secrets. The email script defaults to Gmail SMTP SSL port 465; if your EIA workflow uses a different SSL SMTP provider, configure repository variables `SMTP_HOST`, `SMTP_PORT` or adapt the script to the existing provider.

Workflow checks latest Friday period end, exports only that week, compares source count, maps to Wednesday date (+5 days), appends the next column, validates 84 critical intermodal rows, and emails the full consolidated XLSX and JSON validation report. The same workbook is committed to the repository after successful email, preserving state for subsequent runs. Wednesday/Thursday at 22:30 UTC; duplicate weeks do not generate email. GitHub schedules may be delayed. Manual runs available. If a week is missing, the job fails rather than shift dates: dispatch with the missing Friday date, then rerun for latest. Do not use `--week` to overwrite history.

The 2026-12-02 baseline already includes the sample week. A live API and real SMTP test are still required. Keep the baseline current through December if starting in January; alternatively run the pipeline each week now and compare with the official legacy workbook. No historical values are changed. Chicago, discontinued CP/KCS and unavailable series remain blank; 36 other unmatched legacy rows are logged; numeric zero remains zero. Noncritical differences are logged. Row 2920 and SR3349 are not blocking. The crosswalk is fixed to the provided workbook; new series are logged, not inserted. Rows 1–3839 and columns A–F must remain unchanged. XML append implementation is intentionally specific to the supplied workbook serialization; if Excel resaves or changes its structure, validation may reject it rather than risk misalignment. GitHub branch rules may require adjustments. An SMTP success followed by a Git push failure can result in duplicate email on retry; no weekly data is lost.

Local validation using the original files (without changes):

    python ep724_processor.py --input /path/to/ep724-public-data.json --validate-only

Live manual run:

    python ep724_processor.py
    python email_ep724.py

The current pipeline is not yet deployed. No real emails were sent during development.
