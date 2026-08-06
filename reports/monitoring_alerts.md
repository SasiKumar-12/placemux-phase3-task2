# PlaceMux Matching Service — Monitoring & Alerts

Method: logs bucketed into 15-minute windows, each window evaluated against all 3 SLOs independently. Consecutive breached windows are grouped into a single incident so this reads like a real alert feed, not a duplicate-page storm.

Total windows evaluated: 98
Windows with a breach: 4
Incidents detected: 2

## ALERT 1: AVAILABILITY + LATENCY + QUALITY breach
- **Window:** 2026-08-06 14:00:00 to 2026-08-06 14:30:00 (30 min, 2 monitoring windows)
- Worst p95 latency in window: 951.8 ms (target <= 200 ms)
- Worst error rate in window: 10.33% (target <= 0.50%)
- Worst score std dev in window: 0.0105 (target >= 0.05)
- **Plain-English:** for about 30 minutes, the service returned scores that collapsed toward a near-constant value -- consistent with a silent failure (e.g. a broken upstream feature) rather than a crash, which is exactly the case that goes unnoticed without this alert; latency spiked well past target; the error rate rose above the availability target. This is the alert that would have paged someone.

## ALERT 2: AVAILABILITY + LATENCY + QUALITY breach
- **Window:** 2026-08-06 23:45:00 to 2026-08-07 00:15:00 (30 min, 2 monitoring windows)
- Worst p95 latency in window: 3071.7 ms (target <= 200 ms)
- Worst error rate in window: 13.07% (target <= 0.50%)
- Worst score std dev in window: 0.0076 (target >= 0.05)
- **Plain-English:** for about 30 minutes, the service returned scores that collapsed toward a near-constant value -- consistent with a silent failure (e.g. a broken upstream feature) rather than a crash, which is exactly the case that goes unnoticed without this alert; latency spiked well past target; the error rate rose above the availability target. This is the alert that would have paged someone.

## Failure path — what happens when the model is unavailable

- **Detection:** this monitor, run continuously, fires the moment any 15-minute window breaches a threshold -- not at end-of-day.
- **Paging:** in production this would route to on-call (e.g. PagerDuty/Slack) with the alert type, window, and worst observed values shown above.
- **Degradation:** while an alert is active, traffic should fall back to the non-ML rule-based ranking (see `slo_report.md`), not fail open.
