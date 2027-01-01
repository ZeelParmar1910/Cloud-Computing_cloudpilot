# CloudPilot team protocol

This page says how we work together (Part 1) and how our modules talk to each other (Part 2). For what the project is, read the [README](README.md).

**The five rules that matter most**

1. Nobody changes the contract in Part 2 alone. All four of us agree first.
2. Nothing goes straight into `main`. Every change is a pull request that a teammate checks.
3. No passwords or AWS keys in GitHub, ever.
4. Stuck for 2 hours? Tell the group.
5. Turn AWS servers off when you finish.

---

# Part 1: How we work

## Who decides what

| Area | Owner | Helper if the owner is away |
|---|---|---|
| Scheduling, worker count, experiments, cost | Zeel | Siddhu |
| API, database, file storage, failure alert | Siddhu | Zeel |
| AWS, queues, workers, security, Terraform | Niraj | Avishek |
| Dashboard, job types, workloads, GitHub Actions | Avishek | Niraj |

- The owner decides how their module works inside.
- Anything that affects another module is discussed with that owner first.
- If we disagree, we talk for 15 minutes at most and then vote. In a tie, we choose the simpler option.
- The helper must be able to start and explain the module.

## Communication

**Every day by 20:00**, each person posts in the group chat:

```
Done:
Next:
Blocked by:
```

**Calls** are 20 minutes, every second day, and on the last day of each stage in the schedule. On stage days, each person shows their part working.

If you will be away or late, say so the day before. Nobody has to explain why.

## Working with GitHub

1. Get the latest version: `git switch main`, then `git pull`.
2. Create a branch with your name and topic: `git switch -c zeel/sjf-algorithm`.
3. Make small commits with clear messages, such as `Add SJF ordering`.
4. Push and open a pull request: `git push -u origin zeel/sjf-algorithm`.
5. A teammate checks it within 24 hours, or within 4 hours from 7 January.
6. Merge when it is approved and the tests pass. Delete the branch.

Keep pull requests small enough to check in 15 minutes. If `main` is broken, fixing it comes before everything else.

**A pull request should say:** what changed, how you tested it, and whether it affects another module.

**When you check one, ask:**

- Does it do what it says?
- Does it follow the contract in Part 2?
- Is there a test for the important part?
- Are there any keys, passwords or personal files in it?

## When a task is done

- [ ] It works on your laptop with Docker
- [ ] It has a test for the normal case and one failure case
- [ ] A teammate has checked it
- [ ] It is merged, and `main` still works
- [ ] The README is updated if the way to run or use something changed

"It works on my laptop but is not merged" means not done.

## AWS rules

We have free credits, not money. The account closes when the credits run out.

- We use **one** shared account, and Niraj manages access. Everyone signs in as themselves.
- We use **one** region: Stockholm (`eu-north-1`). Check it at the top right of the AWS console before creating anything.
- **Never upgrade to the Paid plan.** That is what makes real charges possible.
- Create everything with Terraform, so we can remove and rebuild it.
- Say in the chat when you start and stop using AWS.
- Set workers to 0 and stop the main server after every session.
- Niraj checks the remaining credits every second day and posts the number.
- Test on your laptop first. AWS is for deployment, experiments and the demo.

## Secrets and data

- Settings go in a file called `.env`, which is never committed. `.env.example` lists the names without real values.
- On AWS, servers use IAM roles instead of keys.
- **If a key reaches GitHub,** tell the group at once and disable the key first. Deleting the file is not enough, because it stays in the history.
- Use only sample photos, invoices and videos. Never upload a real invoice.

## Experiments

- Stop changing the code before measuring, and write down the commit used.
- Use the same workload files for every algorithm.
- Save raw results in `experiments/results/`. Never edit them by hand.
- Report every run, including bad ones. If a run is invalid, note why and repeat it.

## Using AI tools

- You must be able to explain any code you submit.
- Test AI-written code like any other code.
- Never paste keys or passwords into an AI tool.
- Follow the course rules on AI use and mention it where required.

## If something goes wrong

| Situation | What to do |
|---|---|
| Stuck for 2 hours | Post what you tried and the exact error |
| A stage will be late | Say so at least one day before, so we can cut or share work |
| A teammate cannot continue | Their helper takes over, and we cut from the list in the README |
| AWS fails on 15 January | Run the demo on the laptop, or play the recording |

---

# Part 2: The technical contract

Every module depends on this. To change it, open a pull request titled `CONTRACT: ...`. **All four of us must approve it.**

## Job message

The API sends this to the intake queue:

```json
{
  "schema_version": 1,
  "job_id": "7c1e4b0a-2f55-4a7e-9d0c-3b8f6f1a2e90",
  "job_type": "photo_resize",
  "priority": "high",
  "payload": {
    "input_key": "uploads/7c1e4b0a-2f55-4a7e-9d0c-3b8f6f1a2e90/shoe.jpg",
    "width": 800
  },
  "submitted_at": "2027-01-05T10:15:00Z"
}
```

| Field | Rule |
|---|---|
| `job_id` | A UUID created by the API |
| `job_type` | `photo_resize`, `invoice_ocr` or `video_compress` |
| `priority` | `high` (Express), `medium` (Standard) or `low` (Bulk) |
| `payload.input_key` | Location of the uploaded file. Never the file itself |
| `submitted_at` | UTC time |

The dispatch and failed-jobs queues carry only the ID:

```json
{ "job_id": "7c1e4b0a-2f55-4a7e-9d0c-3b8f6f1a2e90" }
```

## API for the upload page

`standins/api.py` shows a simple working version.

| Step | Request | Answer |
|---|---|---|
| 1. Create a job | `POST /jobs` with `filename`, `job_type`, `priority` | `201` with `job_id` and `upload_url` |
| 2. Upload the file | `PUT` to `upload_url`, with the file as the body | `200` |
| 3. Confirm | `POST /jobs/{job_id}/confirm` | `202`, and the job goes into the intake queue |
| 4. Check | `GET /jobs/{job_id}` | `200` with `status`, `download_url` and `error` |

- `download_url` is empty until the job is `COMPLETED`.
- Until the scheduler has saved a confirmed job, step 4 answers `QUEUED`.
- Wrong input gives `400`, an unknown job `404`, confirming without a file `409`.
- On AWS, both links point to S3 and expire. The bucket must allow `PUT` from our page (CORS).

## Queues and files

| Name | From | To |
|---|---|---|
| `intake` | API | Scheduler |
| `dispatch` | Scheduler | Workers |
| `failed-jobs` | Whoever marks a job `FAILED` | Failure alert |
| `dispatch-dead` | SQS, after a message is received more than 5 times | Failure alert |

| Files | Location |
|---|---|
| Uploaded | `uploads/{job_id}/` |
| Finished | `results/{job_id}/` |

Upload links expire after 10 minutes. The largest allowed file is 50 MB.

## Jobs table

| Column | Meaning | Written by |
|---|---|---|
| `job_id` | Primary key | Scheduler |
| `job_type`, `priority`, `payload` | Copied from the message | Scheduler |
| `estimated_seconds` | Expected run time | Scheduler |
| `status` | See below | Scheduler, worker |
| `attempts` | Times started, at most 3 | Worker |
| `worker_id`, `lease_until` | Who holds the claim, and until when | Worker |
| `submitted_at`, `queued_at`, `dispatched_at` | Waiting times | Scheduler |
| `started_at`, `finished_at` | Processing times | Worker |
| `result`, `error` | Location of the finished file, or why it failed | Worker |
| `run_id` | Experiment the job belongs to, if any | Scheduler |

The API and dashboard only read this table. All times are UTC.

## Measurements table

The scheduler adds one row every 30 seconds. The dashboard and the experiments read it.

| Column | Meaning |
|---|---|
| `recorded_at` | UTC time |
| `algorithm` | `fcfs`, `priority`, `sjf` or `adaptive` |
| `waiting_jobs`, `running_jobs` | Number of jobs |
| `unfinished_seconds` | Estimated work that is not finished |
| `workers`, `desired_workers` | Workers we have, and workers we should have |

## Job statuses

```mermaid
stateDiagram-v2
    [*] --> QUEUED
    QUEUED --> DISPATCHED: scheduler picks it
    DISPATCHED --> RUNNING: worker claims it
    RUNNING --> COMPLETED: result saved
    RUNNING --> QUEUED: error, attempts left
    RUNNING --> FAILED: third attempt failed
    COMPLETED --> [*]
    FAILED --> [*]
```

No other status names are allowed.

## Rules for workers

Receiving a message is **not** permission to run the job. Claim it first:

```sql
UPDATE jobs
SET status = 'RUNNING', worker_id = :me, attempts = attempts + 1,
    started_at = now(), lease_until = now() + interval '60 seconds'
WHERE job_id = :id AND attempts < 3
  AND (status = 'DISPATCHED'
       OR (status = 'RUNNING' AND lease_until < now()));
```

| Situation | What the worker does |
|---|---|
| One row updated | Runs the job |
| No row, and the job is `RUNNING` | Leaves the message alone |
| No row, any other status | Deletes the message |
| The job is still running | Every 20 seconds, extends the claim to 60 seconds and the SQS visibility timeout to 70 seconds |
| The job finishes | Saves the result only if it still holds the claim, then deletes the message |
| The job raises an error | Sets `QUEUED`, or `FAILED` after attempt 3, then deletes the message |

The visibility timeout is 10 seconds longer, so a crashed worker's claim has always expired when the message comes back.

Workers run one job at a time. On AWS, a worker turns on scale-in protection while it is busy and turns it off when idle.

## Rules for the scheduler

- It is the only part that adds rows to the jobs table. If a `job_id` already exists, it ignores the repeat.
- It never has more dispatched, unstarted jobs than idle workers + 1.
- It sends a job again if it stays `DISPATCHED` for over 2 minutes, or if a worker's claim expired over 2 minutes ago.
- It marks a job `FAILED` if its claim expired after attempt 3.
- It is the only part that changes the worker count.
- It records the worker count and backlog every 30 seconds in the `measurements` table.

---

# Part 3: Records

## Decisions

Add a row whenever we decide something that affects more than one person.

| Date | Decision | Reason |
|---|---|---|
| 2026-12-26 | Two queues with a scheduler between them | SQS cannot sort jobs by length or urgency |
| 2026-12-26 | Files for online shops as the use case | Gives the system a real purpose |
| 2026-12-26 | PostgreSQL in Docker, not Amazon RDS | Saves credits |
| 2026-12-26 | Build on laptops first, then AWS Free plan | Zero budget, and a backup for the demo |
| 2027-01-01 | SQS visibility timeout 70 seconds, claim 60 seconds | With equal times, a crashed job could wait an extra minute |
| 2027-01-01 | New `measurements` table | Data for the dashboard and experiments |
| 2027-01-01 | AWS region Stockholm (`eu-north-1`) | Frankfurt needs a plan upgrade. Our EC2 limit in Stockholm is 16 vCPUs, and we need 12 |
| 2027-01-01 | Zeel builds the upload page | Nobody owned it, and the demo starts there |

## Meeting notes template

Copy this into `docs/meetings/YYYY-MM-DD.md`:

```markdown
# Meeting YYYY-MM-DD

Present:
Stage we are in:

## Shown working
-

## Decided
-

## Problems
-

## Tasks
| Task | Who | By when |
|---|---|---|
| | | |
```
