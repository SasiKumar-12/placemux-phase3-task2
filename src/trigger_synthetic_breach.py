"""
trigger_synthetic_breach.py

Stage E requirement: "Trigger a synthetic latency/quality breach and
show the alert firing."

This is the live-demo version of the incident: rather than pointing at
the incident already baked into data/inference_logs.csv, this script
generates ONE fresh 15-minute window of clearly-breaching synthetic
requests, appends it to the existing log, and immediately re-runs the
monitoring check on just that new window -- so you can show, live,
"here's normal traffic, watch me inject a bad window, watch the alert
fire" in front of a reviewer.

Run:
    python src/trigger_synthetic_breach.py
Effect:
    Appends a synthetic breach window to data/inference_logs.csv,
    then evaluates and prints whether it would have fired an alert.
"""

import random
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "inference_logs.csv"

LATENCY_P95_TARGET_MS = 200
AVAILABILITY_TARGET = 0.995
QUALITY_MIN_STD = 0.05


def generate_breach_window(n_requests=200):
    """One clearly-broken 15-minute window: slow, error-prone, degenerate scores."""
    df = pd.read_csv(DATA_PATH)
    df["timestamp"] = pd.to_datetime(df["timestamp"], format="ISO8601")
    last_ts = df["timestamp"].max()
    start = last_ts + timedelta(seconds=1)

    rows = []
    for i in range(n_requests):
        ts = start + timedelta(seconds=i * (15 * 60 / n_requests))
        failed = random.random() < 0.12  # clearly above the 0.5% SLO
        if failed:
            latency = random.uniform(1500, 4000)
            score = ""
            status = "error"
        else:
            latency = max(50, random.gauss(700, 150))  # clearly above 200ms p95 target
            score = round(0.5 + random.gauss(0, 0.008), 4)  # collapsed distribution
            status = "success"

        rows.append({
            "timestamp": ts.isoformat(),
            "request_id": int(df["request_id"].max()) + i + 1,
            "latency_ms": round(latency, 1),
            "status": status,
            "predicted_score": score,
            "in_injected_incident_HIDDEN": True,
        })

    return pd.DataFrame(rows), start, start + timedelta(minutes=15)


def evaluate_window(window_df):
    p95 = window_df["latency_ms"].quantile(0.95)
    error_rate = (window_df["status"] != "success").mean()
    scores = pd.to_numeric(window_df["predicted_score"], errors="coerce").dropna()
    score_std = scores.std() if len(scores) > 1 else float("nan")

    latency_breach = p95 > LATENCY_P95_TARGET_MS
    availability_breach = error_rate > (1 - AVAILABILITY_TARGET)
    quality_breach = (not pd.isna(score_std)) and (score_std < QUALITY_MIN_STD)

    return {
        "p95": p95, "error_rate": error_rate, "score_std": score_std,
        "latency_breach": latency_breach,
        "availability_breach": availability_breach,
        "quality_breach": quality_breach,
    }


def main():
    print("=" * 60)
    print("LIVE DEMO: triggering a synthetic breach window")
    print("=" * 60)

    breach_df, start, end = generate_breach_window()
    print(f"\nGenerated {len(breach_df)} synthetic requests for window "
          f"{start} to {end}\n")

    result = evaluate_window(breach_df)

    print("Evaluating this window against the SLOs:")
    print(f"  p95 latency: {result['p95']:.1f} ms (target <= {LATENCY_P95_TARGET_MS} ms) "
          f"-> {'BREACH' if result['latency_breach'] else 'OK'}")
    print(f"  error rate: {result['error_rate']*100:.2f}% "
          f"(target <= {(1-AVAILABILITY_TARGET)*100:.2f}%) "
          f"-> {'BREACH' if result['availability_breach'] else 'OK'}")
    print(f"  score std dev: {result['score_std']:.4f} (target >= {QUALITY_MIN_STD}) "
          f"-> {'BREACH' if result['quality_breach'] else 'OK'}")

    any_breach = result["latency_breach"] or result["availability_breach"] or result["quality_breach"]
    print("\n" + ("ALERT FIRED — this window would have paged on-call." if any_breach
                  else "No alert — window within SLO."))

    # Append to the real log so monitoring_alerts.py picks it up on next run
    existing_df = pd.read_csv(DATA_PATH)
    existing_df["timestamp"] = pd.to_datetime(existing_df["timestamp"], format="ISO8601")
    full_df = pd.concat([existing_df, breach_df], ignore_index=True)
    full_df.to_csv(DATA_PATH, index=False)
    print(f"\nAppended to {DATA_PATH}. Run 'python src/monitoring_alerts.py' now "
          "to see this new incident show up in the full alert report.")


if __name__ == "__main__":
    main()
