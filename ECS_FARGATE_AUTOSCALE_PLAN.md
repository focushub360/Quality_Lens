# QualityLens Scale-to-Zero Auto-Scaling Plan (ECS Fargate Spot + SQS)

## Goal
Eliminate manual EC2 instance resizing (`t3.small` ↔ `t3.large` / burst workers) while handling both:
- **0-video idle periods:** Workers scale to **0** (`$0` worker compute cost).
- **5,000+ videos/day bursts:** Workers automatically scale out (e.g., 10–25 parallel Fargate tasks) and scale back to **0** once the queue is empty.

---

## Current Bottlenecks
1. **Single-node coupling:** `citnow_backend` (`uvicorn`) on `Quality_lens` (`i-0f103a6f32f8d191c`, `ap-south-1`) currently runs both the FastAPI web server and heavy video/ML processing (Whisper, BART, OpenCV, `ffmpeg`).
2. **Memory & disk sensitivity:**
   - Loading Whisper + BART + concurrent workers spikes RAM (~1.5–4+ GB), causing OOM kills on `t3.small` without swap.
   - Temporary `/tmp/tmp*.mp4` files and Docker build/image cache can fill the 38 GB root disk if not cleaned.
3. **Manual scaling:** Resizing EC2 or spinning up temporary `c6i.2xlarge` workers requires manual intervention.

---

## Target Architecture

```text
React Frontend (Amplify)
        │
        ▼
Caddy + Lightweight FastAPI API (Quality_lens t3.small)
  • Auth, Dashboard, Results, Quota, Excel Upload, Status Polling
  • Never loads Whisper/BART or downloads videos
  • Pushes jobs (single, bulk rows, pilot) ──▶ AWS SQS (Standard Queue + DLQ)
                                                    │
                                                    ▼ (Auto-scales 0 ──▶ N tasks)
                                          ECS Fargate Spot Workers
                                            • Same ECR image (citnow-backend)
                                            • Worker entrypoint (python worker.py)
                                            • 4 vCPU / 8 GB RAM per task
                                            • Fresh ephemeral storage per task
                                            • Writes results ──▶ MongoDB Atlas
```

### Why ECS Fargate Spot + SQS (vs. Lambda / Manual EC2)
- **Runs existing 6.6 GB Docker image as-is:** No 15-minute Lambda timeout and no rewriting `UnifiedMediaAnalyzer`.
- **Zero disk/Docker bloat:** Each Fargate task gets clean ephemeral storage (20 GB default, configurable up to 200 GB) and disappears when scaled down.
- **Scale-to-zero:** `DesiredCount = 0` when SQS `ApproximateNumberOfMessagesVisible == 0`.
- **Cost profile (estimated):**
  - Idle (0 videos): **~$10–15/mo** for `t3.small` API + Caddy (`$0` for workers).
  - 5,000-video burst (~30s CPU time/video = ~42 vCPU-hours): **~$2–4 per burst** on Fargate Spot in `ap-south-1` (4 vCPU / 8 GB tasks, ~15–20 parallel tasks finishing in ~1.5–2 hours).

---

## Implementation Phases

### Phase 1: Decouple Worker Entrypoint in `backend/`
- [ ] Add `backend/worker.py` (long-polling SQS consumer):
  - Polls `SQS_QUEUE_URL` (`WaitTimeSeconds=20`, `MaxNumberOfMessages=1` per worker slot, or 2 concurrent slots per 4 vCPU / 8 GB task).
  - Handles job types:
    1. `bulk_item`: runs `_process_single_video_in_thread(...)`, writes to `analysis_results`, updates `batch_jobs` counters atomically (`$inc` on `processed_urls` / `failed_urls`), and promotes next queued batch when complete.
    2. `single_analysis`: updates `analysis_tasks` status (`processing` → `completed` / `failed`) and writes to `analysis_results`.
    3. `pilot_inspection`: runs `evaluate_pilot_criteria(...)` and stores result in `pilot_tasks` (so `/pilot-inspection/analyze` becomes async + polled instead of blocking HTTP for 1–2 minutes).
  - Guarantees `try / finally` cleanup of any `/tmp/tmp*.mp4` and `.wav` files (also fix [`download_citnow_video`](backend/Dude.py#L457-L487) `except` cleanup).
  - Extends SQS message visibility heartbeat while processing longer videos so messages are not re-delivered prematurely.
- [ ] Add a `WORKER_MODE=api|worker|all` env flag:
  - `api` mode on `Quality_lens`: skips loading `UnifiedMediaAnalyzer` ML models in memory (saves ~1.5+ GB RAM on the API server).
  - `worker` mode on ECS Fargate: runs `python worker.py`.

### Phase 2: AWS Infrastructure (`ap-south-1`)
- [ ] **SQS Queues:**
  - Create `qualitylens-video-jobs` (Standard Queue, Visibility Timeout e.g. `600s`, Receive Wait Time `20s`).
  - Create `qualitylens-video-jobs-dlq` (Dead-Letter Queue, `maxReceiveCount=3`) for poison/corrupt URLs.
- [ ] **IAM Roles:**
  - `ecsTaskExecutionRole`: pull from `234270344010.dkr.ecr.ap-south-1.amazonaws.com/citnow-backend` + CloudWatch Logs.
  - `qualitylensWorkerTaskRole`: SQS `ReceiveMessage` / `DeleteMessage` / `ChangeMessageVisibility` + Bedrock `InvokeModel` (for Nova Pro pilot checks).
  - Grant `Quality_lens` instance role / env credentials `sqs:SendMessage` & `sqs:GetQueueAttributes`.
- [ ] **ECS Cluster & Task Definition:**
  - Create ECS cluster `qualitylens-workers` with capacity providers `FARGATE_SPOT` (primary) and `FARGATE` (fallback).
  - Task definition `qualitylens-worker`:
    - Image: `234270344010.dkr.ecr.ap-south-1.amazonaws.com/citnow-backend:<tag>`
    - Command: `["python", "worker.py"]`
    - Resources: `4 vCPU` / `8192 MiB` RAM (or `2 vCPU` / `4096 MiB` if running 1 video per task)
    - Env / Secrets: `MONGODB_URI`, `MONGODB_DB_NAME`, `SQS_QUEUE_URL`, `AWS_REGION=ap-south-1`

### Phase 3: Scale-to-Zero Auto Scaling Rules
- [ ] Create ECS Service `qualitylens-worker-svc` (`DesiredCount=0`).
- [ ] Configure **Application Auto Scaling** (`min=0`, `max=25`):
  - **Scale Out (Step Scaling on SQS `ApproximateNumberOfMessagesVisible` + `ApproximateNumberOfMessagesNotVisible`):**
    - Queue > 0 → `1` task immediately (for single analyses / pilot)
    - Queue ≥ 50 → `5` tasks
    - Queue ≥ 250 → `12` tasks
    - Queue ≥ 1,000 → `25` tasks
  - **Scale In:**
    - When queue visible + in-flight == `0` for `5 minutes`, scale back to `0` tasks.
- [ ] Add graceful `SIGTERM` handling in `worker.py` so tasks finish their current video before shutting down during scale-in.

### Phase 4: CI/CD & Cutover
- [ ] Update `.github/workflows/` deploy pipeline so pushing to `main`:
  1. Builds & pushes the tagged image to ECR (already in place).
  2. Updates `Quality_lens` API container (`WORKER_MODE=api`).
  3. Registers new ECS Task Definition revision and updates `qualitylens-worker-svc`.
- [ ] Smoke-test with:
  1. `0` videos (confirm `DesiredCount == 0`).
  2. 1 single video via **New Analysis** (confirm scale `0 → 1 → 0`).
  3. 288-link Excel batch (confirm parallel scale-out and clean return to `0`).
  4. Downsize `Quality_lens` back from `t3.large` to `t3.small` once verified, cutting fixed 24/7 EC2 cost.
