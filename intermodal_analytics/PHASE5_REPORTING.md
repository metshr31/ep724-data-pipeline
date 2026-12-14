# Phase 5 — Weekly descriptive reporting

The reporting engine is independent of the STB downloader, converter, mailer, and all existing production workflows. It reads an existing Phase 1 history CSV and optionally the Phase 2 statistics JSON. It writes only to a designated output directory. No scheduled workflow or email has been enabled.

## Generate the report

```bash
python intermodal_analytics/generate_report.py ini_output/intermodal_history.csv --stats ini_output/statistics.json --out ini_report
```

Use a fresh output directory for each reporting date. The standard-library generator produces a portable HTML dashboard, full JSON results, and CSV tables of carrier profiles, comparable seasonal observations, 13-week trends, reporting leads, and the 28-test research appendix. The latest date is detected from the history. The optional statistics file must have a matching report date and all six core current metrics for each carrier; otherwise the program refuses it. This is a consistency check, not full input-provenance verification.

## Optional Excel presentation

```bash
python intermodal_analytics/export_dashboard.py ini_report/report.json --output ini_report/INI_weekly_dashboard.xlsx
```

The optional Excel adapter uses artifact_tool in the environment where it was developed. Availability of that library on GitHub-hosted runners has not been established; it is deliberately not added to the analytics requirements file. The portable HTML/CSV/JSON report has no such dependency. A portable automated Excel export is a Phase 6 integration requirement before promising scheduled XLSX delivery.

## December 9, 2026 acceptance check

The historical snapshot generated six profiles, 60 historical carrier-season rows (including unavailable legacy CPKC rows), 78 weekly trend rows, 14 lead records and 168 research records (138 completed, 30 deferred). The Excel snapshot includes 12 sheets and seven charts. The core dashboard metrics match Phase 1/2. Numeric blanks remain blanks. The CSX November 4 incomplete report is flagged in any affected four-week trend window; automated preceding-window change leads are withheld when the comparison is affected. Other as-reported comparisons are not silently restated. Canadian geographic scope remains uncertified. All comparisons are within carrier; no cross-carrier service ranking is certified. CPKC has only one comparable prior seasonal observation, so no long-term median is shown.

The lead thresholds (25% above the alternative seasonal median, 20% change versus a nonoverlapping prior four weeks, and unusual seasonal rank) are editorial screening decisions, not calibrated significance tests. They can be changed transparently in a future validated revision. Scope and data-quality items count as leads; multiple leads can refer to the same carrier or event. All advanced tests remain in a separately labeled research appendix. No forecast, severe-congestion probability, or automated CUSUM/EWMA notification is approved. Phase 4's revised alarm experiments and prospective CSX shadow forecast remain research, not production.

Next: independent GitHub Actions workflow, isolated historical storage, separate weekly retrieval/validation interface, portable Excel packaging, and manual integration tests before scheduling. Do not modify the original pipeline or interfere with other projects.
