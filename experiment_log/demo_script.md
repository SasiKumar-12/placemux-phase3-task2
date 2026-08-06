# Demo Script — PlaceMux Phase 3, Task 2 (Observability)

## 0. Opening

"This is the observability layer for PlaceMux's matching model service —
SLOs, monitoring/alerting, and an error budget. I'll run the pipeline
live and then trigger a real breach in front of you so you can watch the
alert fire."

Be upfront: "Built and validated on simulated inference logs — same
schema a real APM export would have — since real production telemetry
wasn't available for this task."

## 1. Run the base pipeline

```
python src/generate_inference_logs.py
python src/slo_report.py
python src/monitoring_alerts.py
python src/error_budget.py
```

## 2. Show the SLOs and the gap they reveal

Open `reports/slo_report.md`. Point at: all three SLOs "MET" on the daily
rollup — then explain why that's misleading: "a 20-30 minute real incident
gets averaged away over 24 hours of good traffic. That's the whole reason
windowed monitoring exists — see the next report."

## 3. Show the incident the daily rollup hid

Open `reports/monitoring_alerts.md`. Point at Alert 1 — the pre-existing
incident, caught cleanly with all three breach types and the correct
plain-English reason.

Mention the alert-fatigue fix: "First version of this monitor used
5-minute windows and fired 58 false alerts from ordinary statistical
noise. I widened the window and recalibrated the baseline error rate so
it only fires on real incidents — 0 false positives now."

## 4. Show the error budget

Open `reports/error_budget.md`. Point at the 216-minute monthly budget
and the fact that today's spend traces almost entirely to one incident,
not background noise — "a number I can point to, not a hunch."

## 5. TRIGGER A LIVE BREACH (the Stage E requirement)

```
python src/trigger_synthetic_breach.py
```

Narrate while it runs: "This generates a fresh 15-minute window of
clearly broken traffic — high latency, high error rate, collapsed score
distribution — and evaluates it against the SLOs live."

Point at the printed output: "ALERT FIRED — this window would have paged
on-call." That's the alert firing, live, on demand.

Then:
```
python src/monitoring_alerts.py
```

Point out the new incident now appears in the full report alongside the
original one — "the breach I just triggered is now sitting in the alert
feed."

## 6. Break it on purpose / failure path

Read the "Failure path" section from any report out loud:

"Detection is windowed, not daily — an alert fires within 15 minutes of
a real problem, not at end-of-day. Degradation means while an alert is
active, traffic falls back to a non-ML rule-based ranking rather than
failing outright. Paging routes to on-call with the alert type and worst
observed values attached."

## 7. Close

"Hand-off: these SLOs need to go into DevOps' platform SLO dashboard —
the exact thresholds and the alert logic are documented in
`experiment_log/day1_notes.md` for whoever picks this up."

## Anticipate these questions

- **"Why 15-minute windows?"** → Short enough to page fast, wide enough
  (~750 requests) that normal statistical noise doesn't cross the
  threshold on its own — documented tradeoff, not arbitrary.
- **"Why is the quality floor a std-dev check?"** → A model returning a
  constant/degenerate score is "available" and "fast" by the other two
  SLOs but silently useless — the brief specifically flags this failure
  mode.
- **"Is this real production data?"** → No — be honest, same as Task 1.
