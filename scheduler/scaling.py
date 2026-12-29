"""Decides how many workers should run."""

import math

MIN_WORKERS = 1
MAX_WORKERS = 5
TARGET_SECONDS = 60  # we want the unfinished work done in about this time
LOW_READINGS_NEEDED = 10  # one reading every 30 seconds = 5 minutes


def desired_workers(unfinished_seconds):
    """Unfinished work divided by the target time, always between 1 and 5."""
    wanted = math.ceil(unfinished_seconds / TARGET_SECONDS)
    return max(MIN_WORKERS, min(MAX_WORKERS, wanted))


class WorkerScaler:
    """Adds workers at once, but removes them only after 10 low readings."""

    def __init__(self, current=MIN_WORKERS):
        self.current = current
        self.low_readings = []

    def update(self, unfinished_seconds):
        wanted = desired_workers(unfinished_seconds)
        if wanted >= self.current:
            self.current = wanted
            self.low_readings = []
        else:
            self.low_readings.append(wanted)
            if len(self.low_readings) >= LOW_READINGS_NEEDED:
                self.current = max(self.low_readings)
                self.low_readings = []
        return self.current
