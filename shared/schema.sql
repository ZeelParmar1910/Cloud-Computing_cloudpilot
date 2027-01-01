-- The tables from PROTOCOL.md, Part 2.
-- This is part of the team contract: all four of us must approve changes.
CREATE TABLE IF NOT EXISTS jobs (
    job_id            uuid PRIMARY KEY,
    job_type          text NOT NULL
        CHECK (job_type IN ('photo_resize', 'invoice_ocr', 'video_compress')),
    priority          text NOT NULL CHECK (priority IN ('high', 'medium', 'low')),
    payload           jsonb NOT NULL,
    estimated_seconds double precision NOT NULL,
    status            text NOT NULL DEFAULT 'QUEUED'
        CHECK (status IN ('QUEUED', 'DISPATCHED', 'RUNNING', 'COMPLETED', 'FAILED')),
    attempts          integer NOT NULL DEFAULT 0,
    worker_id         text,
    lease_until       timestamptz,
    submitted_at      timestamptz NOT NULL,
    queued_at         timestamptz NOT NULL DEFAULT now(),
    dispatched_at     timestamptz,
    started_at        timestamptz,
    finished_at       timestamptz,
    result            text,
    error             text,
    run_id            text
);

-- The scheduler looks up jobs by status all the time.
CREATE INDEX IF NOT EXISTS jobs_status ON jobs (status);

-- One row every 30 seconds, written by the scheduler. Used by the dashboard
-- charts and the experiments.
CREATE TABLE IF NOT EXISTS measurements (
    recorded_at        timestamptz NOT NULL DEFAULT now(),
    algorithm          text NOT NULL,
    waiting_jobs       integer NOT NULL, -- QUEUED or DISPATCHED
    running_jobs       integer NOT NULL,
    unfinished_seconds double precision NOT NULL,
    workers            integer NOT NULL, -- workers we have
    desired_workers    integer NOT NULL  -- workers we should have
);
