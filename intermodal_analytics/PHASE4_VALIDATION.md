# Phase 4 — Retrospective validation, December 9, 2026

Status: retrospective validation implemented and executed; production forecasting/notifications remain disabled. All 28 methods stay available in the research engine. No existing STB pipeline code or workflows are changed.

## Reproduction

In the analytics-only environment described in README.md, run:
```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python intermodal_analytics/validate_models.py ini_output/intermodal_history.csv --out validation_output
python intermodal_analytics/paired_error_bootstrap.py validation_output
python intermodal_analytics/alarm_sensitivity.py ini_output/intermodal_history.csv --output validation_output/alarm_sensitivity.json
```

Input SHA-256: 40e51179431c4887824866e7acdd64c0779fdcf7a89479fa8a3afe454b234543.
The validation harness intentionally fixes the retrospective periods for reproducibility. It is not the future weekly forecasting implementation. The nine candidates include three baselines, ridge, random forest, histogram gradient boosting, XGBoost, log-scale Bayesian ridge, and conditional least-squares seasonal AR(1), an alternative to the state-space SARIMAX in the research engine. Annual expanding training folds use earlier calendar years, features lag operating observations at least one week, and common forecast dates are enforced. The latest workbook is a revised-data snapshot, not archived real-time vintages. Selection uses 2021–24 (1,040 carrier-week records), evaluation 2025–26 (504). Both periods have been inspected during research, so this is not independent prospective evidence.

| Railroad | Selected in 2021–24 | Evaluation MAE | Preselected simple baseline MAE | Improvement |
|---|---|---:|---:|---:|
| BNSF | Persistence | 2.547 | 2.547 | 0% |
| UP | Ridge | 1.490 | 0.893 | -66.8% |
| CSX | XGBoost | 1.519 | 2.029 | +25.1% |
| NS | Ridge | 2.426 | 2.526 | +4.0% |
| CN | Seasonal AR(1) | 2.813 | 3.052 | +7.8% |
| CPKC | Insufficient history | — | — | — |

MAE is in loaded stationary intermodal railcars per 1,000 intermodal cars on line. CSX XGBoost beat its preselected four-week mean in both evaluation years (2025: 1.650 vs 2.205; 2026: 1.362 vs 1.816). Paired 20,000-replicate circular block bootstrap with block lengths 3/4/6, stratified by year and uninterrupted date runs, gave positive CSX error-reduction intervals (4-week interval 0.165–0.910). UP's interval is negative (-0.826 to -0.369); NS and CN span zero. Including the flagged CSX outage week changes improvement to 22.3%, still positive. No multiple-comparison or prospective guarantee is implied. Shortening selection to 2023–24 chooses different models for all except CSX, demonstrating sensitivity to the reference period.

Research dashboard gate: show baseline readings for BNSF, UP, NS and CN; CSX XGBoost is the sole candidate for a prospective shadow forecast, not a certified public prediction. CPKC descriptive only; naive evaluation on 79 usable targets gave MAE 7.68 persistence and 8.17 four-week mean. No combined legacy proxy.

Log Bayesian nominal 90% interval coverage: BNSF 87.3%, UP 95.0%, CSX 95.9%, NS 91.2%, CN 79.4%. Coverage alone does not establish useful interval widths or accuracy. Two-week severe-event logistic classification had Brier skill vs frequency baseline of 22.5% BNSF (7 events/100 windows), 23.4% CSX (21/95), and 8.2% CN (56/100). UP and NS had zero severe-event windows in evaluation, so discrimination is untested despite positive Brier skill. Overlapping windows are not independent episodes. Withhold all automated severe-event probabilities pending prospective calibration.

## Alarms

First validation design: 2023–24 thresholds, maximum four starts and 20% active time in calibration, recent two-year seasonal references (exclude 2020–21), two consecutive at/below-median weeks to clear, EWMA lower threshold also required. State continues across year boundaries; missing data interrupts state rather than demonstrating recovery. In 2025–26, EWMA active fractions BNSF 73.5%, UP 3.9%, CSX 80.2%, NS 59.8%, CN 87.3%; some may be real sustained congestion but the frequency is unsuitable for unvalidated notifications. Normal-week activity (at/below reference median) 30.8%, 0%, 33.3%, 38.6%, 66.7%. CUSUM and EWMA standard latest starts BNSF April 1, UP November 18, CSX November 11 after the data gap, NS clear, CN still active from December 2025. No real-time alert claim.

Alternative sensitivity design: require two of the last three readings above the seasonal 75th percentile to start, two consecutive non-elevated readings to clear, compare frozen 2023–24 reference for 2025–26 vs annually adaptive reference, calibration including and excluding 2022. With adaptive reference and 2023–24 calibration, both detectors show BNSF April 8, UP November 25, CSX November 18, NS clear. CN CUSUM clears; EWMA restarts December 9. This alternative reduces normal-week active time, e.g. BNSF EWMA 4%, NS 20%, CN 22%, CSX 4%. It also delays or misses high weeks. Including 2022 yields no qualifying BNSF CUSUM threshold and no BNSF EWMA alerts, and NS is similarly insensitive. Freezing reference moves BNSF episode to March 18 and changes CN status. Treat date sensitivity as substantive. A missing CSX observation is a gap, not service recovery or new onset. Alarms are descriptive statistical warnings, not predictive models, and require external disruption/recovery labels and prospective validation; no false-positive claim can be made from percentile proxies alone. Do not silently tune on 2025–26 outcomes or roll thresholds weekly.

## Data source and editorial rules

- 49 CFR 1250.1 and 1250.2: https://www.govinfo.gov/content/pkg/CFR-2025-title49-vol9/xhtml/CFR-2025-title49-vol9-part1250.html . Categories 3 and 6 have differing inclusion rules: the inventory is by car type and includes certain private-track equipment, while stationary cars are by service type and exclude various categories such as storage, customer placement and interchange placement. The normalized ratio is an index, not the share of shipments or loaded inventory delayed. Category 11 contains originated and interchange-received containers/trailers and has a Sunday–Saturday period vs Saturday–Friday for categories 1–9. Delay burden is a snapshot-based proxy, not observed container-days of delay, and should not be used as a literal duration.
- STB reporting notice https://www.stb.gov/reports-data/rail-service-data/ confirms missing Oct 27–29 observations in CSX week ending Oct 30, 2026 (report Nov 4). Main backtest conservatively excludes entire affected report; sensitivity includes it. Scope of each impacted metric and any subsequent restatement must still be checked. The historical source is not edited.
- https://opendata.stb.gov/pages/average-terminal-dwell-time-visualization-multi-series-new/ confirms CPKC combined reporting begins period ending May 9, 2025. No merger splicing. CN/CPKC field-by-field geographical scope not independently verified; withhold cross-carrier ranking, and treat within-carrier figures as reported rather than fully certified comparable.
- Historical early-December volume-adjusted deviations using all years / exclude 2020–21 / exclude 2020–22: BNSF +21.4/+44.7/+69.1%; UP +51.2/+51.2/+77.2%; CSX +115.8/+168.7/+208.0%; NS +1.2/+1.2/+4.0%; CN +107.9/+107.9/+127.4% (scope caveat); CPKC -28% against 2025 only. Default retain 2022; the alternative does not reverse direction.
- Preserve three quarantined volume-total mismatches. Reconfirm live 2027 API semantics and period alignment. Conditional regression residuals, structural breaks, clustering, elasticity, tipping points, event attribution, and statistical significance remain exploratory rather than causally validated. Historical revision vintages, independent event labels, full field methodology and prospective performance are outstanding.

## Release decision

Retrospective Phase 4 milestone complete. Full scientific/production certification not complete. Phase 5 may build the descriptive dashboard and reporting-lead review with explicit caveats, but forecasts and automated statistical alerts remain shadow/research only until outstanding gates are satisfied. No scheduled workflow, notifications or existing pipeline changes authorized or made.
