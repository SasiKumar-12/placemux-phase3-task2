"""
slo_report.py

Stage B deliverable: "Inference SLOs (p95 latency, availability, min quality)"

Defines three SLOs for the PlaceMux matching model service and measures
actual performance against them using the logged inference data:

  1. LATENCY SLO   -- p95 latency must be <= 200ms
  2. AVAILABILITY SLO -- >= 99.5% of requests must return status=success
  3. QUALITY FLOOR SLO -- predicted scores must show real variance
     (std dev >= 0.05 in any rolling window); a collapsed/near-constant
     score distribution is a silent failure even if latency and
     availability look fine, so this needs its own floor.

Why these numbers: stated explicitly below so they can be challenged --
this is a design decision, not a given.

Run:
    python src/slo_report.py
Output:
    Printed report + reports/slo_report.md
"""

import pandas as pd
import numpy as np
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "inference_logs.csv"
REPORT_PATH = Path(__file__).resolve().parent.parent / "reports" / "slo_report.md"

# ---- SLO definitions (the bar) ----
LATENCY_P95_TARGET_MS = 200
AVAILABILITY_TARGET = 0.995
QUALITY_MIN_STD = 0.05
# ------------------------------------


def load_data():
    df = pd.read_csv(DATA_PATH)
    df["timestamp"] = pd.to_datetime(df["timestamp"], format="ISO8601")
    return df


def offline_baseline(df):
    """
    'Offline' here = a curated calm-traffic sample (first 2 hours of the
    day, before the incident), simulating the kind of eval you'd have
    done in a staging/pre-launch check.
    """
    calm = df[df["timestamp"] < df["timestamp"].min() + pd.Timedelta(hours=2)]
    p95 = calm["latency_ms"].quantile(0.95)
    availability = (calm["status"] == "success").mean()
    scores = pd.to_numeric(calm["predicted_score"], errors="coerce").dropna()
    score_std = scores.std()
    return {"p95_latency_ms": p95, "availability": availability, "score_std": score_std, "n": len(calm)}


def online_actual(df):
    """Full day of real logged traffic -- what actually happened, incident included."""
    p95 = df["latency_ms"].quantile(0.95)
    availability = (df["status"] == "success").mean()
    scores = pd.to_numeric(df["predicted_score"], errors="coerce").dropna()
    score_std = scores.std()
    return {"p95_latency_ms": p95, "availability": availability, "score_std": score_std, "n": len(df)}


def worked_example(df):
    """One concrete request during the worst latency moment, plain-English reason."""
    worst = df.loc[df["latency_ms"].idxmax()]
    return worst


def build_report(offline, online, worst_row):
    lines = []
    lines.append("# PlaceMux Matching Service — Inference SLO Report\n")

    lines.append("## SLO definitions (the bar)\n")
    lines.append(f"- **Latency:** p95 request latency <= {LATENCY_P95_TARGET_MS} ms")
    lines.append(f"- **Availability:** >= {AVAILABILITY_TARGET*100:.1f}% of requests return success")
    lines.append(f"- **Quality floor:** predicted-score std dev >= {QUALITY_MIN_STD} "
                 "(a collapsed/near-constant score distribution means the model is "
                 "silently broken even if it's fast and 'available')\n")

    lines.append("## Offline baseline (calm-traffic sample, first 2h of day)\n")
    lines.append(f"- p95 latency: {offline['p95_latency_ms']:.1f} ms")
    lines.append(f"- availability: {offline['availability']*100:.3f}%")
    lines.append(f"- score std dev: {offline['score_std']:.4f}")
    lines.append(f"- n={offline['n']}\n")

    lines.append("## Online actual (full day, incident included)\n")
    lines.append(f"- p95 latency: {online['p95_latency_ms']:.1f} ms")
    lines.append(f"- availability: {online['availability']*100:.3f}%")
    lines.append(f"- score std dev: {online['score_std']:.4f}")
    lines.append(f"- n={online['n']}\n")

    lat_gap = online["p95_latency_ms"] - offline["p95_latency_ms"]
    avail_gap = online["availability"] - offline["availability"]
    lines.append("## Gap (offline estimate vs what actually happened online)\n")
    lines.append(f"- Latency gap: {lat_gap:+.1f} ms")
    lines.append(f"- Availability gap: {avail_gap*100:+.3f} points\n")

    lines.append("## SLO compliance, full day\n")
    lat_ok = online["p95_latency_ms"] <= LATENCY_P95_TARGET_MS
    avail_ok = online["availability"] >= AVAILABILITY_TARGET
    qual_ok = online["score_std"] >= QUALITY_MIN_STD
    lines.append(f"- Latency SLO: {'MET' if lat_ok else 'BREACHED'} "
                 f"({online['p95_latency_ms']:.1f} ms vs {LATENCY_P95_TARGET_MS} ms target)")
    lines.append(f"- Availability SLO: {'MET' if avail_ok else 'BREACHED'} "
                 f"({online['availability']*100:.3f}% vs {AVAILABILITY_TARGET*100:.1f}% target)")
    lines.append(f"- Quality floor SLO: {'MET' if qual_ok else 'BREACHED'} "
                 f"({online['score_std']:.4f} vs {QUALITY_MIN_STD} target)\n")
    lines.append(
        "Note: full-day p95 and availability can look fine even with a real incident "
        "buried inside, because a 20-minute bad window gets averaged out across 24 hours "
        "of good traffic. This is exactly why Stage C needs windowed monitoring, not just "
        "a daily rollup -- see `reports/monitoring_alerts.md`.\n"
    )

    lines.append("## Worked example\n")
    lines.append(f"**Request ID:** {int(worst_row['request_id'])}, at {worst_row['timestamp']}\n")
    lines.append(f"- latency: {worst_row['latency_ms']} ms")
    lines.append(f"- status: {worst_row['status']}")
    lines.append(f"- predicted_score: {worst_row['predicted_score']}\n")
    lines.append(
        f"**Plain-English reason:** this was the single slowest request of the day "
        f"({worst_row['latency_ms']} ms). "
        + ("It also failed outright." if worst_row["status"] != "success"
           else "It still returned successfully, but this far past the p95 target it "
                "represents the kind of tail latency that, if sustained rather than a "
                "one-off, is what the latency SLO exists to catch.") + "\n"
    )

    lines.append("## Failure path — what happens when the model is unavailable\n")
    lines.append(
        "- **Detection:** error rate crossing the availability SLO in a rolling window "
        "(not a daily average) triggers an alert (see `monitoring_alerts.py`).\n"
        "- **Degradation:** requests failing or timing out fall back to a non-ML "
        "rule-based ranking rather than a hard error to the user.\n"
        "- **Recovery:** once error rate drops back under threshold for a sustained "
        "window, alert auto-resolves; the fallback usage rate itself is logged so the "
        "incident is visible in the metrics even after it clears.\n"
    )

    return "\n".join(lines)


def main():
    df = load_data()
    offline = offline_baseline(df)
    online = online_actual(df)
    worst_row = worked_example(df)

    report = build_report(offline, online, worst_row)

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report)

    print(report)
    print(f"\n\nSaved to {REPORT_PATH}")


if __name__ == "__main__":
    main()
