"""Tries different heavy-load weights for the adaptive algorithm.

Run from the project folder:  python -m experiments.tune

Each number is how much better Adaptive is than the algorithm it must beat:
  longest  against Priority     average  against FCFS     urgent  against SJF
A negative number means Adaptive loses. "worst" is the smallest of the three
over all workloads, so the best setting is the one with the highest "worst".
"""

from statistics import mean

from experiments.simulate import make_workload, simulate
from scheduler import algorithms

KINDS = ["steady", "burst", "overload"]
SEEDS = range(1000, 1012)  # different from simulate.py, so that one is a fair check
CANDIDATES = [(0.3, 0.3), (0.4, 0.2), (0.4, 0.3), (0.5, 0.2), (0.5, 0.3)]


def measure(name, kind):
    rows = []
    for seed in SEEDS:
        result = simulate(name, make_workload(kind, seed))
        waits = [wait for _, wait in result]
        urgent = [wait for job, wait in result if job.priority == "high"]
        rows.append((mean(waits), max(waits), mean(urgent)))
    return [mean(column) for column in zip(*rows)]  # average, longest, urgent


def main():
    fcfs = {kind: measure("fcfs", kind) for kind in KINDS}
    priority = {kind: measure("priority", kind) for kind in KINDS}
    sjf = {kind: measure("sjf", kind) for kind in KINDS}

    print(f"{'weights':<12}{'longest':>9}{'average':>9}{'urgent':>9}{'worst':>9}")
    for weights in CANDIDATES:
        algorithms.HEAVY_WEIGHTS = weights
        longest, average, urgent = [], [], []
        for kind in KINDS:
            ours = measure("adaptive", kind)
            average.append(1 - ours[0] / fcfs[kind][0])
            longest.append(1 - ours[1] / priority[kind][1])
            urgent.append(1 - ours[2] / sjf[kind][2])
        gains = [min(longest), min(average), min(urgent)]
        cells = "".join(f"{gain:>9.0%}" for gain in [*gains, min(gains)])
        print(f"{str(weights):<12}{cells}")


if __name__ == "__main__":
    main()
