import random
import argparse
import os
from datetime import datetime, timedelta

ENDPOINTS = ["/home", "/products", "/search", "/api/data", "/login", "/cart", "/profile", "/checkout"]
ENDPOINT_WEIGHTS = [0.24, 0.22, 0.18, 0.14, 0.08, 0.07, 0.04, 0.03]

# 400 registered users with power-law activity so DAU varies naturally day to day
USERS = [f"user{i}" for i in range(1, 401)]
NORMAL_IPS = [f"192.168.{1 + (i // 240)}.{10 + (i % 240)}" for i in range(400)]
USER_IP = dict(zip(USERS, NORMAL_IPS))

# Attacker IPs with distinct brute-force intensities
ATTACKER_PROFILES = [
    ("103.77.4.21", 0.44),
    ("185.220.9.5", 0.30),
    ("45.33.12.8", 0.18),
    ("91.132.147.88", 0.08),
]

# Diurnal hourly traffic weights (00:00 -> 23:00): quiet overnight, busy daytime & evening
HOURLY_TRAFFIC_WEIGHTS = [
    0.18, 0.12, 0.09, 0.08, 0.10, 0.16,
    0.32, 0.58, 0.85, 1.05, 1.18, 1.25,
    1.20, 1.15, 1.28, 1.24, 1.10, 1.02,
    1.08, 1.18, 1.12, 0.88, 0.58, 0.32,
]


def _pick_weighted_second(day_start):
    hour = random.choices(range(24), weights=HOURLY_TRAFFIC_WEIGHTS, k=1)[0]
    offset = hour * 3600 + random.randint(0, 3599)
    return day_start + timedelta(seconds=offset)


def _daily_cohort(day_start, rng_users, base_fraction):
    """Pick an active user subset and skewed activity weights for one day."""
    # Weekday (Mon-Fri) has higher engagement than Sat/Sun
    is_weekend = day_start.weekday() >= 5
    day_factor = random.uniform(0.58, 0.76) if is_weekend else random.uniform(0.88, 1.22)
    cohort_size = max(20, min(len(rng_users), int(len(rng_users) * base_fraction * day_factor)))

    # Core regulars are more likely to be included on any given day
    user_affinity = [1.0 / ((i + 1) ** 0.55) for i in range(len(rng_users))]
    chosen = set()
    while len(chosen) < cohort_size:
        chosen.update(random.choices(rng_users, weights=user_affinity, k=cohort_size - len(chosen)))
    cohort = list(chosen)
    # Zipf-like request frequency within the day's cohort
    weights = [1.0 / ((i + 1) ** 0.65) for i in range(len(cohort))]
    return cohort, weights, day_factor


def make_log(ts, cohort, cohort_weights, spike_day=False):
    # ~3.8% of traffic = attackers trying to brute-force /login
    if random.random() < 0.038:
        ips, weights = zip(*ATTACKER_PROFILES)
        ip = random.choices(ips, weights=weights, k=1)[0]
        user, endpoint, method, status = "guest", "/login", "POST", 401
    else:
        user = random.choices(cohort, weights=cohort_weights, k=1)[0]
        ip = USER_IP[user]
        endpoint = random.choices(ENDPOINTS, weights=ENDPOINT_WEIGHTS, k=1)[0]
        method = "POST" if endpoint in ("/login", "/checkout") else "GET"

        # Afternoon error spike (14:00-16:00) plus an occasional incident spike
        if 14 <= ts.hour < 16:
            error_chance = 0.28 if spike_day else 0.20
        elif spike_day and 10 <= ts.hour < 12:
            error_chance = 0.14
        else:
            error_chance = 0.035

        if random.random() < error_chance:
            status = random.choices([404, 500, 503], weights=[0.45, 0.35, 0.20], k=1)[0]
        else:
            status = 200

    # Errors are slower than successful requests
    response_time = random.randint(25, 380) if status == 200 else random.randint(420, 2100)
    return (ts, f"{ts:%Y-%m-%d %H:%M:%S},{user},{ip},{endpoint},{method},{status},{response_time}")


def generate(count, days):
    # Align to midnight for clean full-day buckets on the dashboard
    today_midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    start_day = today_midnight - timedelta(days=days)

    # Scale active fraction to request volume so DAU fluctuates naturally (roughly 25%-55% of pool)
    avg_per_day = max(1, count / max(1, days))
    base_fraction = min(0.55, max(0.18, avg_per_day / 2400))

    day_plans = []
    spike_idx = random.randrange(max(1, days))
    for d in range(days):
        day_start = start_day + timedelta(days=d)
        cohort, weights, day_factor = _daily_cohort(day_start, USERS, base_fraction)
        day_plans.append((day_start, cohort, weights, day_factor, d == spike_idx))

    day_weights = [p[3] for p in day_plans]
    logs = []
    for _ in range(count):
        day_start, cohort, weights, _, is_spike = random.choices(day_plans, weights=day_weights, k=1)[0]
        ts = _pick_weighted_second(day_start)
        logs.append(make_log(ts, cohort, weights, spike_day=is_spike))

    logs.sort(key=lambda x: x[0])          # order by time
    return [line for _, line in logs]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=5000)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--out", default="logs/sample.log")
    args = parser.parse_args()

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    lines = generate(args.count, args.days)
    with open(args.out, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote {len(lines)} log lines to {args.out}")