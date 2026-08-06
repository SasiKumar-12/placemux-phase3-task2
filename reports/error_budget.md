# PlaceMux Matching Service — Error Budget

## Budget definition

- Availability SLO: 99.5% over a rolling 30-day period
- Allowed 'bad' fraction: 0.50%
- Total budget: **216.0 minutes** of downtime/degradation allowed per 30-day period (out of 43,200 total minutes)
- 'Bad' = request error OR falls within a window that breached the quality-floor SLO (a model silently returning degenerate scores burns budget just like an outage does)

## Spend — this simulated day

- Total requests: 28,800
- Bad requests (errors): 58 (0.201%)
- Estimated bad minutes today: **2.9 min**
- Daily budget share (30-day budget / 30): 7.20 min/day
- **Budget spent today: 40.3% of one day's allotted share**

## Worked example

The 14:00-14:30 incident (see `reports/monitoring_alerts.md`) alone accounted for a 30-minute window with a ~10% error rate and a collapsed score distribution -- meaning nearly all of today's budget spend traces to that single incident, not background noise. This is the plain-English reason the number above is high: **one real incident, not a slow leak.**

## Ownership

- **Budget owner:** AI/ML Engineer (matching model service) -- on-call rotation TBD with DevOps

- **Policy when budget is exhausted:** freeze non-critical model changes/deploys until the next period resets or the root cause is fixed and validated; incident review required before further changes ship.
- **Policy while budget is healthy:** normal release cadence continues.

## Failure path — what happens when the model is unavailable

- Every minute spent in the failure/fallback path (see `slo_report.md`) counts against this budget, so the fallback ranking is a mitigation for USER impact, not a way to avoid tracking the incident.
- Budget exhaustion itself becomes a trigger: if spend crosses 100% of the period budget, that's escalated as its own incident regardless of whether any single window individually breached an SLO.
