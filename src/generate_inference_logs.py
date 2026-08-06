"""
generate_inference_logs.py

Simulates request-level inference logs for the PlaceMux matching model
service: one row per prediction request, with latency, success/failure,
and the predicted score returned.

Why simulate: real production inference logs weren't available for this
task, so this generates the same schema a real APM/logging system would
produce (timestamp, latency_ms, status, predicted_score), so the SLO,
monitoring, and error-budget pipeline can be built and tested against
realistic structure. Swap in a real export with the same columns and
nothing downstream changes.

Deliberately includes ONE incident window (an injected latency spike +
degenerate/constant score bug) partway through the simulated day, so
Stage C (alerting) and Stage E (trigger a synthetic breach) have a real
event to detect and demo -- not just steady-state traffic.

Run:
    python src/generate_inference_logs.py
Output:
    data/inference_logs.csv
"""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(7)

OUT_PATH = Path(__file__).resolve().parent.parent / "data" / "inference_logs.csv"

# Simulate one day of traffic, one request every ~3 seconds on average
SIM_START = datetime(2026, 8, 6, 0, 0, 0)
SIM_DURATION_HOURS = 24
AVG_REQUESTS_PER_HOUR = 1200

# Incident window: 14:00-14:20, latency spikes and scores collapse to ~0.5 constant
INCIDENT_START = SIM_START + timedelta(hours=14)
INCIDENT_END = SIM_START + timedelta(hours=14, minutes=20)


def normal_latency_ms():
    # Realistic inference latency: mostly fast, occasional slow tail
    base = random.gauss(85, 20)
    if random.random() < 0.02:
        base += random.uniform(150, 400)  # natural tail latency
    return max(5, base)


def incident_latency_ms():
    # During incident: much slower, wide variance (service under strain)
    return max(50, random.gauss(650, 180))


def normal_score():
    # Healthy model: varied scores across a real distribution
    return max(0.0, min(1.0, random.betavariate(2, 2)))


def incident_score():
    # Degenerate/collapsed scores -- classic silent-failure signature
    # (e.g. a broken feature pipeline causing the model to fall back to
    # a near-constant default prediction)
    return round(0.5 + random.gauss(0, 0.01), 4)


def is_failure(in_incident):
    # Small baseline error rate, higher during incident (timeouts/5xxs)
    p_fail = 0.10 if in_incident else 0.0008
    return random.random() < p_fail


def main():
    rows = []
    total_requests = int(AVG_REQUESTS_PER_HOUR * SIM_DURATION_HOURS)
    # Spread requests across the day with light random jitter
    interval_seconds = (SIM_DURATION_HOURS * 3600) / total_requests

    t = SIM_START
    for i in range(total_requests):
        jitter = random.uniform(-interval_seconds * 0.3, interval_seconds * 0.3)
        ts = t + timedelta(seconds=jitter)
        in_incident = INCIDENT_START <= ts <= INCIDENT_END

        failed = is_failure(in_incident)
        if failed:
            latency = incident_latency_ms() if in_incident else random.uniform(1000, 3000)
            score = None
            status = "error"
        else:
            latency = incident_latency_ms() if in_incident else normal_latency_ms()
            score = incident_score() if in_incident else normal_score()
            status = "success"

        rows.append({
            "timestamp": ts.isoformat(),
            "request_id": i + 1,
            "latency_ms": round(latency, 1),
            "status": status,
            "predicted_score": score if score is not None else "",
            "in_injected_incident_HIDDEN": in_incident,  # for your own validation only
        })
        t += timedelta(seconds=interval_seconds)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with open(OUT_PATH, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} inference log rows to {OUT_PATH}")
    print(f"Simulated window: {SIM_START} to {SIM_START + timedelta(hours=SIM_DURATION_HOURS)}")
    print(f"Injected incident window: {INCIDENT_START} to {INCIDENT_END}")
    print("\nNote: 'in_injected_incident_HIDDEN' marks the ground-truth incident")
    print("window for your own validation. In a real system you would NOT have")
    print("this column -- your monitoring should detect the incident from")
    print("latency_ms / status / predicted_score alone. Drop it once you trust")
    print("your alerting logic, to make the exercise realistic.")


if __name__ == "__main__":
    main()
