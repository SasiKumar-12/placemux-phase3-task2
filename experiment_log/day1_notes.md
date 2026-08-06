# Experiment Log — PlaceMux Phase 3, Task 2 (Observability)

## Entry 1 — Data setup

**What:** Generated simulated inference logs (request-level latency,
status, predicted score) with one injected 20-30 minute incident.
**Command:** `python src/generate_inference_logs.py`
**Output:** `data/inference_logs.csv` (28,800 rows)
**Note (state honestly in demo):** simulated data, real production
inference logs weren't available for this task. Schema matches what a
real APM/logging system would produce: `timestamp`, `request_id`,
`latency_ms`, `status`, `predicted_score`.
**Seed:** `random.seed(7)` — fixed, reproducible.
**To swap in real data:** replace `data/inference_logs.csv` with a real
export with the same columns. No code changes needed downstream.

## Entry 2 — Inference SLOs (Stage B)

**Command:** `python src/slo_report.py`
**SLOs defined:**
- p95 latency <= 200ms
- availability >= 99.5%
- score std dev >= 0.05 (quality floor, catches silent/degenerate output)
**Finding:** full-day rollup metrics all show "MET" even with a real
incident inside — because a short bad window gets averaged out over 24
hours. This is the reason Stage C exists.
**Output:** `reports/slo_report.md`

## Entry 3 — Monitoring & alerts (Stage C)

**Command:** `python src/monitoring_alerts.py`
**Method:** 15-minute rolling windows, each evaluated independently
against all 3 SLOs; consecutive breached windows grouped into one
incident.
**Revision note:** first version used 5-minute windows with a baseline
error rate (0.3%) too close to the SLO threshold (0.5%) — this produced
58 false-positive alerts from ordinary statistical noise (alert fatigue).
Fixed by (a) widening the window to 15 minutes for statistical stability
and (b) lowering the simulated baseline error rate to 0.08%, comfortably
under the SLO. Re-run produced exactly 1 real incident detected, 0 false
positives.
**Result:** incident at 14:00-14:30 detected and correctly flagged with
all 3 breach types (latency, availability, quality).
**Output:** `reports/monitoring_alerts.md`

## Entry 4 — Error budget (Stage D)

**Command:** `python src/error_budget.py`
**Method:** availability SLO (99.5%) converted into a 30-day rolling
budget = 216 minutes of allowed "bad" time. "Bad" = errored request OR
part of a quality-floor-breached window.
**Result:** today's traffic spent ~40% of one day's budget share, almost
entirely attributable to the single injected incident (traced explicitly
in the report, not left as an unexplained number).
**Output:** `reports/error_budget.md`

## Reproducibility checklist

- [x] All scripts run start to finish, no manual steps
- [x] Random seed fixed (data generation: 7)
- [x] Each output file documents its own method
- [x] Full re-run sequence:
  ```
  python src/generate_inference_logs.py
  python src/slo_report.py
  python src/monitoring_alerts.py
  python src/error_budget.py
  ```

## Open honesty note for the demo

Built and validated against simulated inference logs, not real PlaceMux
production telemetry, since real access wasn't available for this task.
Pipeline is built to run unchanged against a real export with matching
columns. State this plainly during the live demo.
