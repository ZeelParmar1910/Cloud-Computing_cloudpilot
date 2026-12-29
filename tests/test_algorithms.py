import pytest

from scheduler.algorithms import (
    ALGORITHMS,
    HEAVY_WEIGHTS,
    NORMAL_WEIGHTS,
    Job,
    choose_next,
    score,
)

# One worker, three jobs. C arrived first, then A, then B.
C = Job("C", "medium", 3, queued_at=0)
A = Job("A", "high", 8, queued_at=1)
B = Job("B", "low", 1, queued_at=2)


def run_order(name, jobs, now=2):
    waiting, order = list(jobs), []
    while waiting:
        job = choose_next(name, waiting, now, workers=1)
        waiting.remove(job)
        order.append(job.job_id)
        now += job.estimated_seconds
    return "".join(order)


@pytest.mark.parametrize(
    "name, expected", [("fcfs", "CAB"), ("priority", "ACB"), ("sjf", "BCA")]
)
def test_simple_algorithms_order(name, expected):
    assert run_order(name, [A, B, C]) == expected


@pytest.mark.parametrize("name", ALGORITHMS)
def test_empty_queue_returns_none(name):
    assert choose_next(name, [], now=0, workers=1) is None


@pytest.mark.parametrize("name", ALGORITHMS)
def test_equal_jobs_run_oldest_first(name):
    old = Job("z", "medium", 8, queued_at=0)
    new = Job("a", "medium", 8, queued_at=5)
    assert choose_next(name, [new, old], now=10, workers=1) == old


def test_adaptive_prefers_urgent_job():
    urgent = Job("urgent", "high", 8, queued_at=0)
    bulk = Job("bulk", "low", 8, queued_at=0)
    assert choose_next("adaptive", [bulk, urgent], now=0, workers=1) == urgent


@pytest.mark.parametrize("weights", [NORMAL_WEIGHTS, HEAVY_WEIGHTS])
def test_adaptive_never_starves_a_job(weights):
    # The worst case: a long, low-priority job against a new, short, urgent one.
    old = Job("old", "low", 25, queued_at=0)
    new = Job("new", "high", 2, queued_at=210)
    assert score(old, 210, weights) > score(new, 210, weights)


def test_priority_can_starve_a_job():
    old = Job("old", "low", 25, queued_at=0)
    new = Job("new", "high", 2, queued_at=10_000)
    assert choose_next("priority", [new, old], now=10_000, workers=1) == new


def test_adaptive_prefers_short_jobs_under_heavy_load():
    video = Job("video", "medium", 25, queued_at=0)
    photo = Job("photo", "low", 2, queued_at=0)
    assert choose_next("adaptive", [video, photo], now=0, workers=1) == video
    crowd = [Job(f"v{i}", "low", 25, queued_at=0) for i in range(5)]
    assert choose_next("adaptive", [video, photo, *crowd], now=0, workers=1) == photo
