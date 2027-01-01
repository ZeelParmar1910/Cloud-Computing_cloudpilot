# CloudPilot

CloudPilot processes files for small online shops in the cloud. A shop uploads product photos, invoice scans or product videos. CloudPilot decides which job runs next, starts more servers when work piles up, and removes them when it is quiet.

**Course:** Cloud Computing | **Presentation:** 15 January 2027 | **Budget:** zero

> **Status:** design finished. The scheduler takes jobs from the intake queue, orders them in the database and sends them to the dispatch queue. It also recovers jobs when a worker crashes. The API and worker are only stand-ins. Storage, dashboard and AWS are not built yet. Update this line whenever a milestone is reached.

New to the project? Read this page first, then [PROTOCOL.md](PROTOCOL.md) for our team rules and the exact job format, and [TEAM_START.md](TEAM_START.md) for your first task.

## Contents

- [The problem](#the-problem)
- [How a job moves through the system](#how-a-job-moves-through-the-system)
- [Architecture](#architecture)
- [The three job types](#the-three-job-types)
- [Scheduling: which job runs next](#scheduling-which-job-runs-next)
- [Scaling: how many workers run](#scaling-how-many-workers-run)
- [When something fails](#when-something-fails)
- [Files, security and cost](#files-security-and-cost)
- [Cloud topics we cover](#cloud-topics-we-cover)
- [Technology](#technology)
- [Folder structure](#folder-structure)
- [Getting started](#getting-started)
- [Sample files](#sample-files)
- [Team](#team)
- [Schedule](#schedule)
- [Experiments](#experiments)
- [Presentation demo](#presentation-demo)
- [Words we use](#words-we-use)

## The problem

Shops send work at uneven times. With too few servers, an urgent invoice waits behind 50 videos. With too many, the shop pays for servers that do nothing.

Our research question:

> How much waiting time and cost does adaptive scheduling save compared with simple methods?

## How a job moves through the system

1. The shop picks a file and a plan: Express, Standard or Bulk.
2. The file goes straight to storage (S3). The API then puts a job message in the **intake queue**.
3. The **scheduler** reads the message and saves the job in the database as `QUEUED`.
4. The scheduler picks the best job and sends it to the **dispatch queue**.
5. A **worker** claims the job, processes the file and saves the result to storage.
6. The database records every step, and the **dashboard** shows it live.
7. The shop downloads the finished file.

## Architecture

```mermaid
flowchart LR
    shop[Shop] --> api[API]
    shop -->|upload and download| s3[(File storage<br/>S3)]
    api --> intake[[Intake queue<br/>SQS]]
    intake --> sched[Scheduler]
    sched <-->|waiting jobs| db[(PostgreSQL)]
    sched --> dispatch[[Dispatch queue<br/>SQS]]
    dispatch --> workers[Workers<br/>EC2 Auto Scaling Group]
    sched -.->|desired worker count| workers
    workers <-->|files| s3
    workers -->|status and result| db
    workers -->|failed jobs| failed[[Failed-jobs queue<br/>SQS]]
    failed --> alert[Failure alert<br/>Lambda and email]
    db --> dash[Dashboard]
```

**Why two queues?** SQS cannot sort jobs by length or urgency. Jobs therefore wait in the database, where our scheduler can sort them. The dispatch queue stays very short: never more than the number of idle workers + 1.

**Where it runs:** the API, scheduler, database and dashboard run in Docker on one main server. Workers run on separate EC2 servers.

## The three job types

| Job type | What it does | Tool | Target length |
|---|---|---|---|
| `photo_resize` | Makes web and mobile versions of a product photo | Pillow | 2 s |
| `invoice_ocr` | Reads the text from an invoice scan | Tesseract | 8 s |
| `video_compress` | Compresses a short product video | FFmpeg | 25 s |

## Scheduling: which job runs next

| Algorithm | Rule | Weakness |
|---|---|---|
| FCFS | Oldest job first | Urgent jobs wait behind long ones |
| Priority | Most important plan first | Bulk jobs can wait almost forever |
| SJF | Shortest job first | Long jobs wait, and importance is ignored |
| **Adaptive (ours)** | Combines priority, waiting time and job length | More complex, needs tuning |

Our adaptive scheduler runs the job with the highest score:

```
score = Wp × priority + 0.4 × (seconds waited / 120) + Ws × (1 − estimated seconds / 30)

priority: Express = 1, Standard = 0.5, Bulk = 0
```

| Load | Wp | Ws |
|---|---|---|
| Normal | 0.4 | 0.2 |
| Heavy (over 60 s of work per worker) | 0.4 | 0.3 |

The score keeps rising while a job waits. After 210 seconds, even a long Bulk job beats any new job, so nothing is ignored forever.

These numbers were tuned in a simulation (`experiments/tune.py`). We check them again on the real system.

## Scaling: how many workers run

```
desired workers = round up (estimated seconds of unfinished work / 60), between 1 and 5
```

Example: 40 waiting jobs of 6 seconds each are 240 seconds of work, so we need 4 workers.

- The scheduler checks every 30 seconds.
- It adds workers at once, but removes them only after 5 minutes of low load.
- Only the scheduler sets the worker count. The Auto Scaling Group has no scaling rule of its own.

## When something fails

| Problem | What CloudPilot does |
|---|---|
| The same message arrives twice | Only one worker can claim a job, so it runs once |
| A worker crashes | Its claim expires after 60 seconds and another worker takes the job |
| A job raises an error | It is tried up to 3 times, then marked `FAILED` |
| A job is marked `FAILED` | The team gets an email |
| The scheduler stops | Jobs wait safely until Docker restarts it |

## Files, security and cost

- **Files:** upload and download links expire. Files are private and deleted after 7 days.
- **Security:** each server can only use what it needs. There are no AWS keys in the code. The database is not reachable from the internet.
- **Cost:** we calculate the cost per 1,000 jobs using normal AWS prices, even though we pay with free credits.

## Cloud topics we cover

| Topic | Where it appears |
|---|---|
| Virtual machines | EC2 workers |
| Containers | Docker |
| Messaging | SQS queues |
| Elasticity | Auto Scaling, 1 to 5 workers |
| Object storage | S3 |
| Databases | PostgreSQL |
| Fault tolerance | Retries and crash recovery |
| Monitoring | CloudWatch and our dashboard |
| Security and networking | IAM roles, firewall rules, private files |
| Serverless | Lambda failure alert |
| Automation | Terraform, GitHub Actions |
| Cost | Cost per 1,000 jobs |

## Technology

Everything runs on a laptop first. The same code then runs on AWS with different settings.

| Part | On a laptop | On AWS |
|---|---|---|
| Services | Python in Docker | Python in Docker |
| Queues | ElasticMQ | SQS |
| Files | SeaweedFS | S3 |
| Database | PostgreSQL in Docker | PostgreSQL in Docker |
| Workers | 1 to 5 containers | 1 to 5 EC2 servers |
| Failure alert | Container that prints a message | Lambda and SNS email |
| Setup | Docker Compose | Terraform |

## Folder structure

This is the planned layout. Work in your own folder where possible.

| Folder | Contents | Owner |
|---|---|---|
| `api/` | Uploads, job creation, job status | Siddhu |
| `scheduler/` | Algorithms, dispatch, worker count | Zeel |
| `web/` | Upload page for shops | Zeel |
| `worker/` | Receives, claims and runs jobs | Niraj |
| `worker/jobs/` | Photo, invoice and video processing | Avishek |
| `dashboard/` | Live charts | Avishek |
| `shared/` | Job format and database functions used by every service | Siddhu |
| `alert/` | Failure alert | Siddhu |
| `infra/` | Terraform files | Niraj |
| `experiments/` | Experiment runs, results and cost calculation | Zeel |
| `experiments/workloads/` | Workload generator | Avishek |
| `standins/` | Simple stand-ins for the API and worker, until the real ones exist | Zeel |
| `tests/` | Automated tests | Everyone |

## Getting started

**1. Install these first**

- [Git](https://git-scm.com/downloads)
- Python 3.12 or newer
- [Docker Desktop](https://docs.docker.com/desktop/). On Windows, first run `wsl --install --no-distribution` in PowerShell as administrator, then restart.

**2. Get the code**

```
git clone https://github.com/ZeelParmar1910/Cloud-Computing_cloudpilot.git
cd Cloud-Computing_cloudpilot
```

**3. Install and start** (Docker Desktop must be running)

Windows:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
docker compose up -d --wait
.venv\Scripts\python -m pytest
```

Mac or Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
docker compose up -d --wait
.venv/bin/python -m pytest
```

All tests should pass. If some are **skipped**, the database or queues are not running.

**4. Try it.** On Mac or Linux, use `.venv/bin/python` instead.

| Command | What it shows |
|---|---|
| `.venv\Scripts\python -m scheduler.demo_database` | Each algorithm choosing jobs from the database |
| `.venv\Scripts\python -m experiments.simulate` | The four algorithms compared |
| `docker compose stop` | Stops everything and keeps the database. Queued messages are lost |
| `docker compose down -v` | **Deletes** the local database. Needed after `shared/schema.sql` changes |

**5. See the whole workflow.** Use three terminals:

| Terminal | Command |
|---|---|
| 1 | `.venv\Scripts\python -m scheduler.main` |
| 2 | `.venv\Scripts\python -m standins.worker` |
| 3 | `.venv\Scripts\python -m standins.producer` |

The producer sends six jobs, the scheduler orders them and the worker finishes them. Stop with Ctrl+C.

**6. Use the upload page.** Keep the scheduler and worker running, and start `.venv\Scripts\python -m standins.api`. Then open http://127.0.0.1:8000. The stand-ins do not change files, so the download is the original file.

**7. Watch a job survive a crash**

1. Run the scheduler, and a slow worker: `.venv\Scripts\python -m standins.worker 20`
2. Run the producer, then press Ctrl+C in the worker window while a job is running.
3. Start a normal worker: `.venv\Scripts\python -m standins.worker`

After about 70 seconds, the interrupted job runs again and shows `attempt 2`.

## Sample files

CloudPilot does not train a model, so it has no training dataset. The experiments use generated workloads, and workers process a small set of sample files:

| Files | Source |
|---|---|
| About 20 product photos | [Amazon Berkeley Objects](https://registry.opendata.aws/amazon-berkeley-objects/), CC BY-NC 4.0, credit required |
| About 20 invoices | [FATURA](https://zenodo.org/records/10371464), computer-generated. Check the licence before use |
| 3 short videos | Filmed by us |

Keep them in a folder called `sample-files/`. Git ignores it, so they are shared outside GitHub.

## Team

| Person | Main responsibility | Also owns |
|---|---|---|
| Zeel | Scheduling algorithms and worker count | Experiments, cost calculation, upload page |
| Siddhu | API and database | File storage, failure alert |
| Niraj | AWS setup, queues, workers | Security, Terraform |
| Avishek | Dashboard and CloudWatch | Job types, workload generator, GitHub Actions |

Everyone should be able to explain the whole system, not only their own part.

## Schedule

| Dates | Goal | Done when |
|---|---|---|
| 27–28 Dec | Agree the contract, open the AWS account | Everyone can run one empty service in Docker |
| 29 Dec – 2 Jan | Basic workflow on a laptop, oldest job first | An uploaded photo comes back resized |
| 3–6 Jan | All algorithms, retries, invoice and video jobs, live charts, tests | All four algorithms run on the same workload |
| 7–9 Jan | Everything on AWS | A burst adds workers, and they are removed afterwards |
| **9 Jan** | **No new features after today** | |
| 10–11 Jan | Experiments and cost | Both comparisons have results |
| 12–13 Jan | Slides, recorded backup, first rehearsal | The demo works twice in a row |
| 14 Jan | Final rehearsal, no code changes | The laptop backup is ready |
| **15 Jan** | **Presentation** | |

If we fall behind, we cut in this order: Lambda alert, GitHub Actions, learned job-length estimates, video jobs, extra charts. Storage, security and cost stay.

## Experiments

| Comparison | Settings | What we measure |
|---|---|---|
| Scheduling | FCFS, Priority, SJF, Adaptive, each with 3 fixed workers | Average, 95th percentile and longest wait; wait for Express jobs |
| Scaling | 1 fixed worker, 5 fixed workers, autoscaling 1 to 5 | Throughput, wait, worker use, cost per 1,000 jobs |

Every setting runs three times on the same workloads: steady, sudden burst and overload.

We succeed if:

- Every job ends as `COMPLETED` or `FAILED`, and none has two results.
- Adaptive beats Priority on longest wait, FCFS on average wait, and SJF on Express wait.
- Autoscaling uses less worker time than 5 fixed workers and has shorter waits than 1 fixed worker.

We report the real results, even where Adaptive does not win.

## Presentation demo

1. Upload a batch of photos, invoices and one video.
2. Watch the queue grow and new workers start.
3. Send an Express invoice and watch it move ahead.
4. Stop a worker in the middle of a job and watch the job recover.
5. Open the finished files.
6. Show the experiment results for speed and cost.

Backups: a recorded demo, and the full system running on one laptop.

## Words we use

| Word | Meaning |
|---|---|
| Job | One file to process |
| Producer | Anything that creates jobs: the shop page or the workload generator |
| Queue | A waiting line for messages |
| Worker | A server that processes one job at a time |
| Claim | A worker's temporary right to run a job |
| Backlog | Work that is not finished yet, measured in seconds |
| Burst | Many jobs arriving at once |
| Autoscaling | Adding and removing workers automatically |
| Starvation | A job waiting forever because others always go first |
