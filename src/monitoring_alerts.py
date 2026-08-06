"""
monitoring_alerts.py

Stage C deliverable: "Monitoring + alerts on model latency and score
distribution"

Where slo_report.py answers "did we meet the SLO over the whole day"
(hides short incidents), this script answers "would we have PAGED
SOMEONE while it was happening" -- it walks the logs in short rolling
windows and fires an alert the moment any window breaches:

  - latency alert: window p95 latency > LATENCY_P95_TARGET_MS
  - availability alert: window error rate > (1 - AVAILABILITY_TARGET)
  - quality alert: window score std dev < QUALITY_MIN_STD
    (a collapsed/near-constant score distribution -- the "silently
    returning garbage" case the brief specifically calls out)

Consecutive breached windows are grouped into a single incident so the
demo shows one clean alert per real event, not dozens of duplicate pages.

Run:
    python src/monitoring_alerts.py
Output:
    Printed alert log + reports/monitoring_alerts.md
"""

import pandas as pd
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "inference_logs.csv"
REPORT_PATH = Path(__file__).resolve().parent.parent / "reports" / "monitoring_alerts.md"

# Same SLO targets as slo_report.py -- kept in sync manually for now;
# if these diverge, that's itself a defect to flag in a real system.
LATENCY_P95_TARGET_MS = 200
AVAILABILITY_TARGET = 0.995
QUALITY_MIN_STD = 0.05

WINDOW_MINUTES = 15  # short enough to page fast, wide enough (~750 requests)
                       # that normal statistical noise doesn't cross the
                       # error-rate threshold on its own


def load_data():
    df = pd.read_csv(DATA_PATH)
    df["timestamp"] = pd.to_datetime(df["timestamp"], format="ISO8601")
    return df


def evaluate_windows(df):
    """Bucket requests into fixed windows and evaluate each window against all 3 SLOs."""
    df = df.set_index("timestamp")
    windows = []

    for window_start, group in df.groupby(pd.Grouper(freq=f"{WINDOW_MINUTES}min")):
        if len(group) == 0:
            continue
        p95 = group["latency_ms"].quantile(0.95)
        error_rate = (group["status"] != "success").mean()
        scores = pd.to_numeric(group["predicted_score"], errors="coerce").dropna()
        score_std = scores.std() if len(scores) > 1 else float("nan")

        latency_breach = p95 > LATENCY_P95_TARGET_MS
        availability_breach = error_rate > (1 - AVAILABILITY_TARGET)
        quality_breach = (not pd.isna(score_std)) and (score_std < QUALITY_MIN_STD)

        windows.append({
            "window_start": window_start,
            "n_requests": len(group),
            "p95_latency_ms": p95,
            "error_rate": error_rate,
            "score_std": score_std,
            "latency_breach": latency_breach,
            "availability_breach": availability_breach,
            "quality_breach": quality_breach,
            "any_breach": latency_breach or availability_breach or quality_breach,
        })

    return pd.DataFrame(windows)


def group_into_incidents(windows_df):
    """Collapse consecutive breached windows into single incidents (one alert, not N)."""
    incidents = []
    current = None

    for _, row in windows_df.iterrows():
        if row["any_breach"]:
            if current is None:
                current = {
                    "start": row["window_start"],
                    "end": row["window_start"] + pd.Timedelta(minutes=WINDOW_MINUTES),
                    "types": set(),
                    "worst_p95": row["p95_latency_ms"],
                    "worst_error_rate": row["error_rate"],
                    "worst_score_std": row["score_std"],
                    "n_windows": 1,
                }
            else:
                current["end"] = row["window_start"] + pd.Timedelta(minutes=WINDOW_MINUTES)
                current["worst_p95"] = max(current["worst_p95"], row["p95_latency_ms"])
                current["worst_error_rate"] = max(current["worst_error_rate"], row["error_rate"])
                if not pd.isna(row["score_std"]):
                    current["worst_score_std"] = min(current["worst_score_std"], row["score_std"])
                current["n_windows"] += 1
            if row["latency_breach"]:
                current["types"].add("LATENCY")
            if row["availability_breach"]:
                current["types"].add("AVAILABILITY")
            if row["quality_breach"]:
                current["types"].add("QUALITY")
        else:
            if current is not None:
                incidents.append(current)
                current = None

    if current is not None:
        incidents.append(current)

    return incidents


def build_report(windows_df, incidents):
    lines = []
    lines.append("# PlaceMux Matching Service — Monitoring & Alerts\n")
    lines.append(
        f"Method: logs bucketed into {WINDOW_MINUTES}-minute windows, each window "
        "evaluated against all 3 SLOs independently. Consecutive breached windows "
        "are grouped into a single incident so this reads like a real alert feed, "
        "not a duplicate-page storm.\n"
    )
    lines.append(f"Total windows evaluated: {len(windows_df)}")
    lines.append(f"Windows with a breach: {int(windows_df['any_breach'].sum())}")
    lines.append(f"Incidents detected: {len(incidents)}\n")

    if not incidents:
        lines.append("No incidents detected in this run.\n")
    else:
        for i, inc in enumerate(incidents, start=1):
            duration_min = (inc["end"] - inc["start"]).total_seconds() / 60
            lines.append(f"## ALERT {i}: {' + '.join(sorted(inc['types']))} breach")
            lines.append(f"- **Window:** {inc['start']} to {inc['end']} ({duration_min:.0f} min, "
                         f"{inc['n_windows']} monitoring windows)")
            lines.append(f"- Worst p95 latency in window: {inc['worst_p95']:.1f} ms "
                         f"(target <= {LATENCY_P95_TARGET_MS} ms)")
            lines.append(f"- Worst error rate in window: {inc['worst_error_rate']*100:.2f}% "
                         f"(target <= {(1-AVAILABILITY_TARGET)*100:.2f}%)")
            if not pd.isna(inc["worst_score_std"]):
                lines.append(f"- Worst score std dev in window: {inc['worst_score_std']:.4f} "
                             f"(target >= {QUALITY_MIN_STD})")
            clauses = []
            if "QUALITY" in inc["types"]:
                clauses.append(
                    "the service returned scores that collapsed toward a near-constant "
                    "value -- consistent with a silent failure (e.g. a broken upstream "
                    "feature) rather than a crash, which is exactly the case that goes "
                    "unnoticed without this alert"
                )
            if "LATENCY" in inc["types"]:
                clauses.append("latency spiked well past target")
            if "AVAILABILITY" in inc["types"]:
                clauses.append("the error rate rose above the availability target")
            lines.append(
                f"- **Plain-English:** for about {duration_min:.0f} minutes, "
                + "; ".join(clauses) + ". This is the alert that would have paged someone.\n"
            )

    lines.append("## Failure path — what happens when the model is unavailable\n")
    lines.append(
        "- **Detection:** this monitor, run continuously, fires the moment any "
        f"{WINDOW_MINUTES}-minute window breaches a threshold -- not at end-of-day.\n"
        "- **Paging:** in production this would route to on-call (e.g. PagerDuty/Slack) "
        "with the alert type, window, and worst observed values shown above.\n"
        "- **Degradation:** while an alert is active, traffic should fall back to the "
        "non-ML rule-based ranking (see `slo_report.md`), not fail open.\n"
    )

    return "\n".join(lines)


def main():
    df = load_data()
    windows_df = evaluate_windows(df)
    incidents = group_into_incidents(windows_df)
    report = build_report(windows_df, incidents)

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report)

    print(report)
    print(f"\n\nSaved to {REPORT_PATH}")


if __name__ == "__main__":
    main()
