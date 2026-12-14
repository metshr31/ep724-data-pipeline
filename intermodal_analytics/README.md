# Intermodal Network Intelligence — Phase 2

This is an independent research project in the same public repository as the EP724 delivery pipeline. It does not import, modify, schedule, or execute the existing downloader, converter, email program, or production workflow. Inputs are read-only. No automated analytics workflow is enabled.

## Reproduce the research

Use Python 3.11 or later in a separate environment (the initial run used the pinned package versions below).

```bash
python -m venv .ini-venv
source .ini-venv/bin/activate
pip install -r intermodal_analytics/requirements.txt
python intermodal_analytics/intermodal_analytics.py "EP724 Master.xlsx" --out-dir ini_output
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python intermodal_analytics/statistical_engine.py ini_output/intermodal_history.csv --output ini_output/statistics.json
```

The phase-one reader also accepts additional legacy-layout weekly workbooks after the master. Do not overwrite the historical master. Input date and schema conflicts must be resolved explicitly.

For a historical event comparison, add `--event BNSF=2026-10-24 --event UP=2026-10-24`. The UP date is a comparison window, not a claim that UP experienced the Gallup derailment. Other carriers need separately documented event dates. The post-event peak is the observed maximum through the analysis date; unrelated subsequent disruptions can confound this measure.

The output is machine-readable JSON, with all 28 named tests for each of BNSF, UP, CSX, NS, CN and CPKC. Each test has an ok, insufficient, or error status. Insufficient means the test was withheld, not a zero result. Errors cause a nonzero program exit. Warnings are retained; a completed test is not equivalent to a validated model. No report is emailed or posted. Use --carriers BNSF UP to restrict the run.

## Methods and guardrails

- Tests 1–3: rolling-four-week metrics, comparable calendar-period historical ranks, medians including/excluding 2020–21, and conventional/robust Z-scores.
- Tests 4–9: Spearman correlations, conditional ridge regression on log1p(idle ratio), retrospective single change point with a BIC comparison, CUSUM, paired 13-week HAC comparison with 52-week lags, and segmented volume regression versus a linear benchmark.
- Tests 10–13: lagged ridge, random forest, seasonal AR(1) and K-means. Forecast features use observations available by the forecast origin, and model fitting excludes targets in the latest calendar year.
- Tests 14–19: elasticity of log(loaded+1), quantile regression, HAC-adjusted predictive lag tests with Bonferroni correction, isolation forest, PCA, and two-state Markov regime modeling.
- Tests 20–24: censored congestion episodes, event-specific half-recovery, net and positive cumulative excess railcar-days in the latest calendar year, event windows, and EWMA.
- Tests 25–28: two-week severe-congestion probability, gradient boosting/XGBoost, log-scale Bayesian regression, and circular moving-block bootstrap.
- Alarms use a robust recent two-year seasonal reference, excluding 2020–21, and historical walk-forward calibration over the last three prior calendar years. At least 104 calibration weeks are required. State continues across New Year; missing observations reset the state. CUSUM groups repeated signals into episodes, and EWMA uses a lower clearing threshold. These changes may produce different dates from the earlier prototype. Calibration does not use current-year observations, but design choices were informed by exploratory results; independent backtesting is still needed.
- Missing observations remain missing. Four-week ratios are ratios of complete four-week averages. Lag features follow the actual Wednesday calendar. No merger splicing. CPKC begins in May 2025 in the initial source workbook; short-history tests are withheld. CN and CPKC reporting-territory comparability is not certified.
- Same-week regression and predictive lag tests do not establish causation. Intermodal railcar counts and container handling activity are not unique shipments or on-time delivery measures. No lane- or terminal-level inference is supported.
- The latest calendar year is an exploratory evaluation period. Forecast accuracy is assessed against simple persistence and moving-average benchmarks where applicable. Different feature sets can have different eligible evaluation dates. Full rolling backtesting, common-sample model comparisons, frozen model versions, threshold sensitivity, and independently documented disruptions are required before operational deployment.

## Initial integration check

The December 9, 2026 historical workbook produced 168 attempted tests: 138 completed, 30 explicitly deferred, and zero calculation errors. All six current-carrier normalized congestion measures reproduced the phase-one output. BNSF and UP used the October 24 event comparison date; CSX, NS and CN had no event dates; CPKC was withheld from most models due to limited history.

This is an exploratory research engine, not a publication-ready model or an automated reporting system. No existing project files are modified.
