# PlaceMux Matching Service — Inference SLO Report

## SLO definitions (the bar)

- **Latency:** p95 request latency <= 200 ms
- **Availability:** >= 99.5% of requests return success
- **Quality floor:** predicted-score std dev >= 0.05 (a collapsed/near-constant score distribution means the model is silently broken even if it's fast and 'available')

## Offline baseline (calm-traffic sample, first 2h of day)

- p95 latency: 123.6 ms
- availability: 99.958%
- score std dev: 0.2228
- n=2401

## Online actual (full day, incident included)

- p95 latency: 127.6 ms
- availability: 99.799%
- score std dev: 0.2222
- n=28800

## Gap (offline estimate vs what actually happened online)

- Latency gap: +4.0 ms
- Availability gap: -0.160 points

## SLO compliance, full day

- Latency SLO: MET (127.6 ms vs 200 ms target)
- Availability SLO: MET (99.799% vs 99.5% target)
- Quality floor SLO: MET (0.2222 vs 0.05 target)

Note: full-day p95 and availability can look fine even with a real incident buried inside, because a 20-minute bad window gets averaged out across 24 hours of good traffic. This is exactly why Stage C needs windowed monitoring, not just a daily rollup -- see `reports/monitoring_alerts.md`.

## Worked example

**Request ID:** 14136, at 2026-08-06 11:46:44.638875

- latency: 2998.1 ms
- status: error
- predicted_score: nan

**Plain-English reason:** this was the single slowest request of the day (2998.1 ms). It also failed outright.

## Failure path — what happens when the model is unavailable

- **Detection:** error rate crossing the availability SLO in a rolling window (not a daily average) triggers an alert (see `monitoring_alerts.py`).
- **Degradation:** requests failing or timing out fall back to a non-ML rule-based ranking rather than a hard error to the user.
- **Recovery:** once error rate drops back under threshold for a sustained window, alert auto-resolves; the fallback usage rate itself is logged so the incident is visible in the metrics even after it clears.
