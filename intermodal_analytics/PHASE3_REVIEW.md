# Phase 3 — Six-carrier research review

Status: exploratory analysis reviewed, not certified for automated forecasting or publication.
Source: Phase 1 extracted EP724 data through report date 2026-12-09 and Phase 2 statistical-engine JSON. The original EP724 downloader and all existing production workflows are outside this project.

## Coverage and interpretation

| Carrier | Completed / attempted | Loaded idle per 1,000 cars (4w) | Stationary loaded car-days per 1,000 units (4w) | Prior-year comparison of delay burden |
|---|---:|---:|---:|---:|
| BNSF | 28/28 | 17.03 | 19.96 | +103.4% |
| UP | 28/28 | 7.85 | 10.67 | +472.2% |
| CSX | 26/28 | 9.28 | 7.25 | +260.9% |
| NS | 26/28 | 6.63 | 5.83 | +7.0% |
| CN | 26/28 | 2.70 | 1.33 | +4.5% |
| CPKC | 4/28 | 12.11 | 17.51 | -28.0% |

All values refer to reported intermodal metrics, not shipment-level delays. No cross-carrier ranking is certified. Canadian reporting scope requires review. CSX, NS and CN lack documented event dates for tests 21 and 23. The CPKC combined series has 83 reported weeks, including only 34 in the pre-2026 training period. Do not splice CP and KCS legacy data or lower the minimum-history gate simply to obtain more model outputs.

STB confirms the reporting transition: separate CP and KCS through period ending May 3, 2025; combined CPKC from period ending May 9, 2025 (publication date May 14). Reference: https://opendata.stb.gov/pages/average-terminal-dwell-time-visualization-multi-series-new/

## Review of diagnostics

- CSX: Third-highest comparable early-December equipment and volume-adjusted congestion in ten observations (2017 and 2021 were higher); 91.6th historical all-season percentile on the equipment measure. October 14 is an exploratory change-point candidate (BIC gain 25.2), and the revised EWMA episode starts November 18. Conditional model expected 2.41 versus actual 9.28, but model error and omitted variables limit interpretation. The 13-week paired HAC comparison is +4.61 (95% CI +2.16 to +7.05); block-bootstrap intervals are above zero. The latest weekly reading has fallen, but the four-week series remains elevated. The STB reporting page mentions an outage impacting CSXT data for period ending October 30, 2026; confirm the affected metrics and original submission before attributing any change to railroad operations. See https://www.stb.gov/reports-data/rail-service-data/.
- NS: Fifth-highest comparable early December on both metrics; volume-adjusted congestion approximately 1.2% above its 2017–25 median excluding 2020–21. The model's conditional estimate is 6.81 versus actual 6.63. Neither the HAC comparison nor all bootstrap specifications consistently exclude zero. No active EWMA or CUSUM episode. The July 29 change-point candidate has negative BIC gain and should not be treated as an established change.
- CN: The latest four-week equipment ratio is slightly below the comparable 2025 window; delay burden is slightly above. Both measures improved markedly from early October. Only 1.79 loaded stationary cars per day in the latest four weeks; small absolute counts amplify percentage changes. EWMA has cleared while CUSUM remains active from December 10, 2025. These alarms need recovery-rule review. Conditional model fit is weak; severe-event classification AUC is about 0.52. Do not issue probabilistic alerts or claim a validated forecast. Verify geographic scope of all numerator and denominator series.
- CPKC: Both current four-week congestion ratios are lower than the one available comparable prior December; the 13-week HAC confidence interval spans zero. No ten-year comparison, calibrated alarm or advanced forecast is supportable from the combined series alone.

## Phase 4 acceptance gates

1. Verify category-specific methodology and reporting scope, including CN/CPKC and source reporting breaks/revisions. Confirm the scope of the CSXT October 30 outage. Preserve raw data and explicitly mark affected metrics. Phase 1 identifies three component-total discrepancies (two CSX fields in September 2020 and one UP field in July 2026); do not impute the quarantined volumes.
2. Use rolling-origin historical evaluation, fixed horizon and identical eligible dates for competing models. Select models only with training/validation data; reserve untouched periods or subsequent prospective weeks for evaluation. Do not confuse the already-inspected 2026 sample with independent confirmation.
3. Compare against persistence and four-week moving-average baselines. Initial results favor lagged ridge for BNSF and CSX, moving average for UP and CN, and log-scale Bayesian regression for NS. These are candidates, not approved models.
4. Review calibration and clearing rules for CUSUM/EWMA, including sustained CUSUM activation, false-alert frequency, event-level detection and missing-week resets. CSX and CN illustrate why a start-count budget alone is insufficient.
5. Report uncertainty and baseline comparisons for every forecast. Validate severe-event probabilities using event counts, calibration and Brier skill, not AUC alone. NS has no qualifying 2026 severe events, so discrimination is untested.
6. Test robustness of historical percentiles and benchmarks to structural breaks and extraordinary years. Use the full period and the alternative 2020–21 exclusion, retaining 2022 unless explicitly justified. Do not treat retrospective breakpoints or conditional residuals as causal findings.
7. Recheck all model inputs, date alignment, forecast leakage, minimum sample requirements, convergence, and reproducibility. Confirm event-specific recovery studies only after documenting the disruption and comparison design. Keep all 28 methods available for research, but withhold weak outputs from operational monitoring.

No automated execution is enabled. Phase 3 reviews the available 168 test records (138 completed, 30 deferred); it does not claim that all six railroads have adequate history for all methods. Phase 4 is not complete. No changes to the original project are required.
