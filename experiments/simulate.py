"""Compares the algorithms on your laptop, without Docker or AWS.

Run from the project folder:  python -m experiments.simulate

The numbers come from a simulation. They are a guide for tuning, not the
final results: those must come from the real system.
"""

import random
from statistics import mean

from scheduler.algorithms import ALGORITHMS, Job, choose_next

WORKERS = 3
JOBS = 300
REPEATS = 30
JOB_LENGTHS = [2, 8, 25]  # photo, invoice, video
AVERAGE_GAP = {"steady": 4.5, "overload": 3.6}  # seconds between new jobs


def make_workload(kind, seed):
    """The same seed always gives the same jobs, so the comparison is fair."""
    rng = random.Random(seed)
    now, jobs = 0.0, []
    for number in range(JOBS):
        if kind == "burst":
            now = 0.0 if number < JOBS // 3 else now + rng.expovariate(1 / 6)
        else:
            now += rng.expovariate(1 / AVERAGE_GAP[kind])
        level = rng.choice(["high", "medium", "low"])
        jobs.append(Job(f"{number:04}", level, rng.choice(JOB_LENGTHS), now))
    return jobs


def simulate(name, jobs, workers=WORKERS):
    """Return a list of (job, seconds it waited)."""
    arriving, waiting, finished = list(jobs), [], []
    free_at = [0.0] * workers
    while arriving or waiting:
        worker = free_at.index(min(free_at))
        now = free_at[worker]
        if not waiting:
            now = max(now, arriving[0].queued_at)
        while arriving and arriving[0].queued_at <= now:
            waiting.append(arriving.pop(0))
        job = choose_next(name, waiting, now, workers)
        waiting.remove(job)
        finished.append((job, now - job.queued_at))
        free_at[worker] = now + job.estimated_seconds
    return finished


def main():
    for kind in ["steady", "burst", "overload"]:
        print(f"\n{kind} (seconds waited, {WORKERS} workers)")
        print(f"{'algorithm':<10}{'average':>9}{'longest':>9}{'high priority':>15}")
        for name in ALGORITHMS:
            rows = []
            for seed in range(REPEATS):
                result = simulate(name, make_workload(kind, seed))
                waits = [wait for _, wait in result]
                urgent = [wait for job, wait in result if job.priority == "high"]
                rows.append((mean(waits), max(waits), mean(urgent)))
            average, longest, high = (mean(column) for column in zip(*rows))
            print(f"{name:<10}{average:>9.1f}{longest:>9.1f}{high:>15.1f}")


if __name__ == "__main__":
    main()
