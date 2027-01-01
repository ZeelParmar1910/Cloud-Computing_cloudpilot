# Your first task

Everyone can start now, without waiting for the others. First follow **Getting started** in the [README](README.md), and read Part 2 of [PROTOCOL.md](PROTOCOL.md).

The tools named here are suggestions. The owner of each part decides.

## What already exists

| Part | Where | Status |
|---|---|---|
| Four scheduling algorithms | `scheduler/algorithms.py` | Working and tested |
| Worker-count rule | `scheduler/scaling.py` | Working and tested, not connected to AWS |
| Jobs table | `shared/schema.sql` | Working, needs everyone's approval |
| Database connection | `shared/database.py` | Working |
| Saving and choosing jobs | `scheduler/store.py` | Working and tested |
| Local queues and `Queue` helper | `shared/queues.py` | Working and tested |
| Scheduler: intake to dispatch | `scheduler/main.py` | Working and tested |
| Recovery after a crash | `scheduler/recovery.py` | Working and tested |
| Measurements for charts | `measurements` table | One row every 30 seconds |
| Upload page | `web/` | Working with the stand-in API |
| Stand-in API and worker | `standins/` | Working, to be replaced |
| API, workers, file storage, dashboard, AWS | | Not started |

Use the shared connection instead of writing your own:

```python
from shared.database import connect, create_tables

with connect() as connection:
    create_tables(connection)
    for job in connection.execute("SELECT job_id, status FROM jobs"):
        print(job["job_id"], job["status"])
```

Use the shared queue helper the same way. The code is identical on AWS:

```python
from shared.queues import Queue, connect_sqs

dispatch = Queue(connect_sqs(), "dispatch")
for message in dispatch.receive(most=1, wait=1):
    print(message.json()["job_id"])
    dispatch.delete(message)
```

Start it while the scheduler and producer run, but not the stand-in worker, or both will take jobs.

## Who needs what from whom

| Needed | From | For | By |
|---|---|---|---|
| Approval of `shared/schema.sql` | All | All | 30 Dec |
| Claim, complete and retry functions | Siddhu | Niraj | 31 Dec |
| `photo_resize` function | Avishek | Niraj | 31 Dec |
| Local file storage | Siddhu | Niraj | 1 Jan |

## Zeel: scheduler

- **Next:** set the number of workers on AWS.
- **Needs:** the Auto Scaling Group from Niraj.
- **Done when:** a burst of jobs adds workers, and they are removed afterwards.

## Siddhu: API, database, file storage

1. Review `shared/schema.sql`.
2. Write `claim`, `complete` and `retry` functions in `shared/jobs.py`, using the SQL and rules in PROTOCOL.md. Niraj needs these first.
3. Add a local S3-compatible server, such as SeaweedFS, to `compose.yaml`.
4. Build the API in `api/`, for example with FastAPI. It replaces `standins/api.py` and answers the four requests listed in PROTOCOL.md, so the upload page works without changes.

- **Without the others:** test the functions against the local database. `tests/test_store.py` shows how.
- **Done when:** two workers try to claim the same job and only one succeeds.

## Niraj: AWS, queues, workers

1. Open the AWS account. The owner must never have had one before.
2. Check that SQS and Auto Scaling open, and check the EC2 vCPU limit. We need 12, so **request an increase now**, because the answer can take time.
3. Write the worker loop in `worker/`: receive, claim, run, save, delete. Start from `standins/worker.py`.
4. Start `infra/` with Terraform: one queue and one server first.

- **Without the others:** let the worker run a function that only sleeps for 2 seconds.
- **Done when:** you stop a worker in the middle of a job and another one finishes it.

## Avishek: dashboard, job types, workloads

1. Collect the sample files listed in the README.
2. Write the three jobs in `worker/jobs/` as plain functions, starting with `photo_resize`:

   ```python
   def photo_resize(input_file, output_folder, options):
       """Process one file and return the path of the finished file."""
   ```

3. Measure how long each one takes. The targets are 2, 8 and 25 seconds.
4. Build the dashboard in `dashboard/`, for example with Streamlit: jobs per status, waiting times, worker count. The `jobs` and `measurements` tables have the data.

- **Without the others:** the functions need only a file. For the dashboard, insert made-up jobs into your local database.
- **Done when:** one sample photo becomes a web version and a mobile version.

## Every time you start something

```
git switch main
git pull
git switch -c yourname/topic
```

Then open a pull request. Nothing goes straight into `main`.
