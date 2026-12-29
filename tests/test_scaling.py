import pytest

from scheduler.scaling import WorkerScaler, desired_workers


@pytest.mark.parametrize(
    "seconds, workers", [(0, 1), (60, 1), (61, 2), (240, 4), (300, 5), (9999, 5)]
)
def test_desired_workers(seconds, workers):
    assert desired_workers(seconds) == workers


def test_adds_workers_at_once():
    assert WorkerScaler().update(240) == 4


def test_removes_workers_only_after_ten_low_readings():
    scaler = WorkerScaler(current=4)
    assert [scaler.update(0) for _ in range(9)] == [4] * 9
    assert scaler.update(0) == 1


def test_a_new_burst_restarts_the_countdown():
    scaler = WorkerScaler(current=4)
    for _ in range(9):
        scaler.update(0)
    scaler.update(240)
    assert scaler.update(0) == 4
