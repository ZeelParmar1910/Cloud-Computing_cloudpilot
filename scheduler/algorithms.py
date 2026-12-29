"""The four scheduling algorithms.

Every algorithm answers one question: which waiting job should run next?
They are plain functions with no database, queue or AWS code, so they are
easy to test and can be reused by the simulator and the real scheduler.
"""

from dataclasses import dataclass

PRIORITY_VALUE = {"high": 1.0, "medium": 0.5, "low": 0.0}

WAITING_WEIGHT = 0.4
WAITING_SCALE = 120  # seconds of waiting that are worth one full WAITING_WEIGHT
LONGEST_JOB = 30  # seconds; used to turn a job length into a 0-to-1 value
HEAVY_LOAD = 60  # seconds of waiting work per worker

NORMAL_WEIGHTS = (0.4, 0.2)  # (priority weight, short-job weight)
HEAVY_WEIGHTS = (0.4, 0.3)  # tuned with experiments/tune.py


@dataclass(frozen=True)
class Job:
    job_id: str
    priority: str  # "high", "medium" or "low"
    estimated_seconds: float
    queued_at: float  # time in seconds


def fcfs(jobs, now, workers):
    """First come, first served: the oldest job."""
    return min(jobs, key=lambda job: (job.queued_at, job.job_id))


def priority(jobs, now, workers):
    """The most important job. Equal priority: the oldest."""
    return min(
        jobs,
        key=lambda job: (-PRIORITY_VALUE[job.priority], job.queued_at, job.job_id),
    )


def sjf(jobs, now, workers):
    """Shortest job first. Equal length: the oldest."""
    return min(
        jobs, key=lambda job: (job.estimated_seconds, job.queued_at, job.job_id)
    )


def choose_weights(jobs, workers):
    """Under heavy load, short jobs count for more so the queue clears faster."""
    work_per_worker = sum(job.estimated_seconds for job in jobs) / max(workers, 1)
    return HEAVY_WEIGHTS if work_per_worker > HEAVY_LOAD else NORMAL_WEIGHTS


def score(job, now, weights):
    """The adaptive score. The waiting part has no limit, so no job starves."""
    priority_weight, short_weight = weights
    waited = max(now - job.queued_at, 0)
    return (
        priority_weight * PRIORITY_VALUE[job.priority]
        + WAITING_WEIGHT * (waited / WAITING_SCALE)
        + short_weight * (1 - job.estimated_seconds / LONGEST_JOB)
    )


def adaptive(jobs, now, workers):
    """The job with the highest score. Equal score: the oldest."""
    weights = choose_weights(jobs, workers)
    return min(
        jobs, key=lambda job: (-score(job, now, weights), job.queued_at, job.job_id)
    )


ALGORITHMS = {"fcfs": fcfs, "priority": priority, "sjf": sjf, "adaptive": adaptive}


def choose_next(name, jobs, now, workers):
    """Return the next job, or None when nothing is waiting."""
    if not jobs:
        return None
    return ALGORITHMS[name](jobs, now, workers)
