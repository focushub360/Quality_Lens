"""
ECS Fargate SQS Worker for QualityLens.

Long-polls AWS SQS for video analysis jobs (`single_analysis` and `bulk_item`),
processes them using the existing UnifiedMediaAnalyzer pipeline in `main.py`,
writes results directly to MongoDB, and exits gracefully on SIGTERM.
"""

import asyncio
import json
import logging
import os
import signal
from datetime import datetime as dt

import boto3
from bson import ObjectId

import main
from Dude import UnifiedMediaAnalyzer

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s [worker] %(message)s",
)
logger = logging.getLogger("qualitylens.worker")

AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
SQS_QUEUE_URL = os.getenv("SQS_QUEUE_URL", "").strip()
WORKER_CONCURRENCY = max(1, int(os.getenv("CONCURRENCY_LIMIT", "2")))
VISIBILITY_TIMEOUT = int(os.getenv("SQS_VISIBILITY_TIMEOUT", "600"))
HEARTBEAT_INTERVAL = int(os.getenv("SQS_HEARTBEAT_INTERVAL", "120"))

_shutdown_event = asyncio.Event()


def _handle_signal(signum, _frame):
    logger.info("Received signal %s; draining in-flight jobs before exit.", signum)
    _shutdown_event.set()


async def _visibility_heartbeat(sqs_client, receipt_handle: str, stop_event: asyncio.Event):
    """Extend SQS message visibility while a long video is still being analyzed."""
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=HEARTBEAT_INTERVAL)
            break
        except asyncio.TimeoutError:
            try:
                await asyncio.to_thread(
                    sqs_client.change_message_visibility,
                    QueueUrl=SQS_QUEUE_URL,
                    ReceiptHandle=receipt_handle,
                    VisibilityTimeout=VISIBILITY_TIMEOUT,
                )
            except Exception as exc:
                logger.warning("Failed to extend SQS visibility timeout: %s", exc)


async def _maybe_finalize_batch(batch_id: str):
    """Mark a bulk batch COMPLETED and promote the next queued batch when all URLs finish."""
    if not batch_id or main.batch_collection is None:
        return
    batch_doc = await main.batch_collection.find_one({"_id": ObjectId(batch_id)})
    if not batch_doc:
        return
    total = batch_doc.get("total_urls") or 0
    done = (batch_doc.get("processed_urls") or 0) + (batch_doc.get("failed_urls") or 0)
    if total > 0 and done >= total:
        res = await main.batch_collection.update_one(
            {
                "_id": ObjectId(batch_id),
                "status": {"$in": [main.BatchStatus.PROCESSING.value, "processing", "running", "in_progress"]},
            },
            {
                "$set": {
                    "status": main.BatchStatus.COMPLETED.value,
                    "completed_at": dt.utcnow(),
                    "updated_at": dt.utcnow(),
                }
            },
        )
        if res.modified_count:
            logger.info("Batch %s completed (%s/%s). Promoting next queued batch.", batch_id, done, total)
            await main._promote_next_queued_batch()


async def _process_message(sqs_client, msg: dict):
    receipt_handle = msg["ReceiptHandle"]
    stop_hb = asyncio.Event()
    hb_task = asyncio.create_task(_visibility_heartbeat(sqs_client, receipt_handle, stop_hb))
    try:
        payload = json.loads(msg["Body"])
        job_type = payload.get("job_type")

        if job_type == "single_analysis":
            await main.process_single_analysis_task(
                task_id=payload["task_id"],
                citnow_url=payload["citnow_url"],
                transcription_language=payload.get("transcription_language", "auto"),
                target_language=payload.get("target_language", "en"),
                submitted_by_user_id=payload.get("submitted_by_user_id", ""),
                dealer_id=payload.get("dealer_id"),
            )
        elif job_type == "bulk_item":
            batch_id = payload["batch_id"]
            batch_doc = await main.batch_collection.find_one({"_id": ObjectId(batch_id)}, {"status": 1})
            if batch_doc and batch_doc.get("status") == main.BatchStatus.CANCELLED.value:
                logger.info("Skipping cancelled batch %s item %s.", batch_id, payload.get("order"))
            else:
                await main._process_single_batch_url_item(
                    batch_id=batch_id,
                    url=payload["url"],
                    order=int(payload["order"]),
                    transcription_language=payload.get("transcription_language", "auto"),
                    target_language=payload.get("target_language", "en"),
                    submitted_by_user_id=payload.get("submitted_by_user_id", ""),
                    dealer_id=payload.get("dealer_id"),
                )
                await _maybe_finalize_batch(batch_id)
        else:
            logger.warning("Unknown SQS job_type %r; acknowledging message.", job_type)

        await asyncio.to_thread(
            sqs_client.delete_message,
            QueueUrl=SQS_QUEUE_URL,
            ReceiptHandle=receipt_handle,
        )
    except Exception:
        logger.exception("SQS job failed; leaving message for retry / DLQ.")
    finally:
        stop_hb.set()
        hb_task.cancel()
        try:
            await hb_task
        except asyncio.CancelledError:
            pass


async def _worker_loop(slot_id: int, sqs_client):
    logger.info("Worker slot %s started.", slot_id)
    while not _shutdown_event.is_set():
        try:
            resp = await asyncio.to_thread(
                sqs_client.receive_message,
                QueueUrl=SQS_QUEUE_URL,
                MaxNumberOfMessages=1,
                WaitTimeSeconds=20,
                VisibilityTimeout=VISIBILITY_TIMEOUT,
            )
            messages = resp.get("Messages", [])
            if not messages:
                continue
            for msg in messages:
                await _process_message(sqs_client, msg)
        except Exception as exc:
            logger.error("Worker slot %s receive error: %s", slot_id, exc)
            await asyncio.sleep(5)
    logger.info("Worker slot %s stopped.", slot_id)


async def run_worker():
    if not SQS_QUEUE_URL:
        raise RuntimeError("SQS_QUEUE_URL is required when running worker.py")

    await main.connect_to_mongo()
    main.analyzer = UnifiedMediaAnalyzer()
    logger.info("MongoDB connected and UnifiedMediaAnalyzer ready (concurrency=%s).", WORKER_CONCURRENCY)

    sqs_client = boto3.client("sqs", region_name=AWS_REGION)
    slots = [asyncio.create_task(_worker_loop(i + 1, sqs_client)) for i in range(WORKER_CONCURRENCY)]
    await asyncio.gather(*slots)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    asyncio.run(run_worker())
