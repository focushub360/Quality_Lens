"""
Temporary Burst Worker for High-Throughput Bulk Video Analysis (e.g. 16k videos in ~2-3 hrs).

Run across N temporary Spot EC2 instances (e.g. 8 x c6i.4xlarge with --workers 8 each = 64 workers),
writing directly to the shared MongoDB Atlas `analysis_results` collection.
When finished, terminate the temporary Spot instances to return to normal single-server operation.

Usage:
    python burst_worker.py --input urls.xlsx --shard 0 --num-shards 8 --workers 8 --dealer-id <dealer_id>
    python burst_worker.py --input urls.csv --shard 0 --num-shards 1 --workers 4 --dry-run
"""

import argparse
import asyncio
import csv
import os
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime as dt

from dotenv import load_dotenv

load_dotenv()


def load_rows_from_file(file_path: str):
    """Load URLs and optional metadata rows from .xlsx, .csv, or .txt."""
    ext = os.path.splitext(file_path)[1].lower()
    rows = []

    if ext in (".xlsx", ".xls"):
        import pandas as pd
        df = pd.read_excel(file_path)
        df = df.fillna("")
        rows = df.to_dict(orient="records")
    elif ext == ".csv":
        with open(file_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            rows = [dict(r) for r in reader]
    else:
        with open(file_path, "r", encoding="utf-8") as f:
            for line in f:
                u = line.strip()
                if u and not u.startswith("#"):
                    rows.append({"url": u})

    # Normalize URL extraction
    url_keys = ("citnow_url", "video_url", "page_url", "url", "link", "citnow link", "citnow_link")
    normalized = []
    for row in rows:
        url = ""
        for k in url_keys:
            for rk, rv in row.items():
                if rk.strip().lower() == k and str(rv).strip().startswith("http"):
                    url = str(rv).strip()
                    break
            if url:
                break
        if not url:
            for rv in row.values():
                s = str(rv).strip()
                if s.startswith("http"):
                    url = s
                    break
        if url:
            normalized.append((url, row))
    return normalized


def apply_excel_metadata(processed_results: dict, excel_row: dict, clean_fn):
    """Apply Excel metadata fields identically to main._process_single_batch_url_item."""
    if not excel_row:
        return
    excel_row_cleaned = clean_fn(excel_row)
    processed_results["excel_metadata"] = excel_row_cleaned
    meta = processed_results.setdefault("citnow_metadata", {})
    if not isinstance(meta, dict):
        meta = {}
        processed_results["citnow_metadata"] = meta

    mapping = {
        "Location Name": "dealership",
        "Vehicle ID": "vehicle",
        "VIN": "vin",
        "date": "date",
        "Vehicle Make": "brand",
        "VP Display Name": "vp_display_name",
        "Excluded from Stats": "excluded_from_stats",
        "New/Used": "new_used",
    }
    for excel_key, meta_key in mapping.items():
        for k, v in excel_row_cleaned.items():
            if k.strip().lower() == excel_key.lower() and v not in (None, ""):
                meta[meta_key] = v
                break

    processed_results["citnow_dealership"] = meta.get("dealership") or processed_results.get("citnow_dealership")
    processed_results["citnow_vehicle"] = meta.get("vehicle") or processed_results.get("citnow_vehicle")
    processed_results["citnow_registration"] = meta.get("registration") or meta.get("vehicle") or processed_results.get("citnow_registration")
    processed_results["citnow_vin"] = meta.get("vin") or processed_results.get("citnow_vin")
    processed_results["citnow_brand"] = meta.get("brand") or processed_results.get("citnow_brand")

    excel_date = meta.get("date")
    if excel_date:
        for fmt in ("%d-%m-%Y %H:%M", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M", "%Y/%m/%d %H:%M"):
            try:
                parsed_dt = dt.strptime(str(excel_date).strip(), fmt)
                processed_results["created_at"] = parsed_dt
                processed_results["processing_timestamp"] = parsed_dt.isoformat()
                break
            except ValueError:
                continue


async def run_burst(args):
    # Ensure backend dir is on sys.path
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)

    all_items = load_rows_from_file(args.input)
    print(f"[Shard {args.shard}/{args.num_shards}] Loaded {len(all_items)} URLs from {args.input}")

    # Shard deterministically
    shard_items = [item for idx, item in enumerate(all_items) if idx % args.num_shards == args.shard]
    print(f"[Shard {args.shard}/{args.num_shards}] Assigned {len(shard_items)} URLs to this shard")

    import main as app_main
    from Dude import UnifiedMediaAnalyzer

    await app_main.connect_to_mongo()

    # Skip URLs already analyzed in MongoDB
    existing_urls = set()
    if not args.no_skip_existing:
        cursor = app_main.results_collection.find({}, {"input_source": 1, "_id": 0})
        async for doc in cursor:
            src = doc.get("input_source")
            if src:
                existing_urls.add(src.strip())
    pending = [(u, r) for (u, r) in shard_items if u not in existing_urls]
    print(
        f"[Shard {args.shard}/{args.num_shards}] Skipping {len(shard_items) - len(pending)} already-analyzed URLs; "
        f"{len(pending)} remaining to process."
    )

    if args.dry_run or not pending:
        print("Dry-run complete (or nothing pending). Exiting.")
        return

    # Initialize analyzer & thread pool for this worker process
    if args.whisper_model:
        os.environ["WHISPER_MODEL"] = args.whisper_model
    whisper_model = os.getenv("WHISPER_MODEL", "base")
    app_main.MAX_WORKERS = args.workers
    app_main.CONCURRENCY_LIMIT = args.workers
    app_main.executor = ThreadPoolExecutor(max_workers=args.workers)
    app_main.semaphore = asyncio.Semaphore(args.workers)
    app_main.analyzer = UnifiedMediaAnalyzer()

    queue = asyncio.Queue()
    for idx, item in enumerate(pending, start=1):
        queue.put_nowait((idx, item[0], item[1]))

    stats = {"ok": 0, "err": 0, "start": time.time()}
    stats_lock = asyncio.Lock()

    async def worker_loop(wid: int):
        while not queue.empty():
            try:
                order, url, row = queue.get_nowait()
            except asyncio.QueueEmpty:
                break

            try:
                processed_results, err = await app_main._run_analysis_pipeline(
                    url,
                    args.lang,
                    args.target,
                    args.user_id,
                    args.dealer_id,
                )
                if err or not processed_results:
                    async with stats_lock:
                        stats["err"] += 1
                else:
                    if args.batch_id:
                        processed_results["batch_id"] = args.batch_id
                    processed_results["processing_order"] = order
                    processed_results["target_language"] = args.target
                    if isinstance(processed_results.get("created_at"), str):
                        try:
                            processed_results["created_at"] = dt.fromisoformat(processed_results["created_at"])
                        except Exception:
                            processed_results["created_at"] = dt.utcnow()
                    apply_excel_metadata(processed_results, row, app_main.clean_results)
                    await app_main.results_collection.insert_one(processed_results)
                    async with stats_lock:
                        stats["ok"] += 1
            except Exception as ex:
                print(f"[Worker {wid}] Failed on {url[:60]}: {ex}")
                async with stats_lock:
                    stats["err"] += 1
            finally:
                queue.task_done()
                async with stats_lock:
                    done = stats["ok"] + stats["err"]
                    if done % 25 == 0 or done == len(pending):
                        elapsed = max(1.0, time.time() - stats["start"])
                        rate_min = (done / elapsed) * 60.0
                        eta_min = (len(pending) - done) / max(0.01, rate_min)
                        print(
                            f"[Shard {args.shard}] Progress: {done}/{len(pending)} "
                            f"(ok={stats['ok']}, err={stats['err']}) | {rate_min:.1f} vids/min | ETA: {eta_min:.1f} min"
                        )

    workers = [asyncio.create_task(worker_loop(i)) for i in range(args.workers)]
    await asyncio.gather(*workers)
    app_main.executor.shutdown(wait=False)
    print(f"[Shard {args.shard}] Finished! ok={stats['ok']}, err={stats['err']}")


async def run_watch_db(args):
    """Watch MongoDB `batch_jobs` for active web-app uploads and claim URLs atomically across workers."""
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)

    import main as app_main
    from Dude import UnifiedMediaAnalyzer

    await app_main.connect_to_mongo()
    from pymongo.errors import DuplicateKeyError

    if args.whisper_model:
        os.environ["WHISPER_MODEL"] = args.whisper_model
    whisper_model = os.getenv("WHISPER_MODEL", "base")
    app_main.MAX_WORKERS = args.workers
    app_main.CONCURRENCY_LIMIT = args.workers
    app_main.executor = ThreadPoolExecutor(max_workers=args.workers)
    app_main.semaphore = asyncio.Semaphore(args.workers)
    app_main.analyzer = UnifiedMediaAnalyzer()

    claims_col = app_main.db["burst_claims"]
    nodes_col = app_main.db["worker_nodes"]
    node_id = f"{socket.gethostname()}:{os.getpid()}"
    last_hb = 0.0
    stats = {"ok": 0, "err": 0, "start": time.time()}
    stats_lock = asyncio.Lock()

    print(f"[Watch-DB] Polling MongoDB batch_jobs with {args.workers} workers (whisper={whisper_model})...")

    async def process_claimed_item(batch_doc: dict, idx: int, url: str):
        batch_id = str(batch_doc["_id"])
        t_lang = batch_doc.get("transcription_language", "auto")
        target = batch_doc.get("target_language", "en")
        user_id = batch_doc.get("submitted_by_user_id", "burst_worker")
        dealer_id = batch_doc.get("dealer_id")

        try:
            processed_results, err = await app_main._run_analysis_pipeline(
                url, t_lang, target, user_id, dealer_id
            )
            if err or not processed_results:
                await app_main.batch_collection.update_one(
                    {"_id": batch_doc["_id"]},
                    {"$inc": {"failed_urls": 1}, "$set": {"updated_at": dt.utcnow()}},
                )
                async with stats_lock:
                    stats["err"] += 1
            else:
                processed_results["batch_id"] = batch_id
                processed_results["processing_order"] = idx + 1
                processed_results["target_language"] = target
                if isinstance(processed_results.get("created_at"), str):
                    try:
                        processed_results["created_at"] = dt.fromisoformat(processed_results["created_at"])
                    except Exception:
                        processed_results["created_at"] = dt.utcnow()
                excel_row = await app_main._get_excel_row_metadata(batch_id, idx)
                apply_excel_metadata(processed_results, excel_row, app_main.clean_results)
                await app_main.results_collection.insert_one(processed_results)
                await app_main.batch_collection.update_one(
                    {"_id": batch_doc["_id"]},
                    {"$inc": {"processed_urls": 1}, "$set": {"updated_at": dt.utcnow()}},
                )
                async with stats_lock:
                    stats["ok"] += 1
        except Exception as ex:
            print(f"[Watch-DB] Error on batch {batch_id} #{idx + 1}: {ex}")
            async with stats_lock:
                stats["err"] += 1

        async with stats_lock:
            done = stats["ok"] + stats["err"]
            if done % 10 == 0:
                elapsed = max(1.0, time.time() - stats["start"])
                print(f"[Watch-DB] Processed={done} (ok={stats['ok']}, err={stats['err']}) | {(done/elapsed)*60:.1f} vids/min")

        # Mark batch completed if all URLs are done
        latest = await app_main.batch_collection.find_one({"_id": batch_doc["_id"]})
        if latest and latest.get("status") == "processing":
            total = latest.get("total_urls") or 0
            done_cnt = (latest.get("processed_urls") or 0) + (latest.get("failed_urls") or 0)
            if total > 0 and done_cnt >= total:
                await app_main.batch_collection.update_one(
                    {"_id": batch_doc["_id"], "status": "processing"},
                    {"$set": {"status": "completed", "completed_at": dt.utcnow(), "updated_at": dt.utcnow()}},
                )
                print(f"[Watch-DB] Batch {batch_id} marked COMPLETED ({done_cnt}/{total}).")
                # Immediately promote oldest queued batch so cluster never sits idle
                still_running = await app_main.batch_collection.find_one({"status": "processing"})
                if not still_running:
                    nxt = await app_main.batch_collection.find_one_and_update(
                        {"status": "queued"},
                        {"$set": {"status": "processing", "started_at": dt.utcnow(), "updated_at": dt.utcnow()}},
                        sort=[("created_at", 1)],
                    )
                    if nxt:
                        print(f"[Watch-DB] Promoted queued batch {nxt['_id']} ({nxt.get('original_filename')}) -> processing.")

    active_tasks = set()
    try:
        while True:
            now_ts = time.time()
            if now_ts - last_hb >= 10.0:
                last_hb = now_ts
                try:
                    import psutil
                    cores = psutil.cpu_count() or 1
                    cpu_used = round((psutil.cpu_percent(interval=None) / 100.0) * cores, 1)
                    vm = psutil.virtual_memory()
                    await nodes_col.update_one(
                        {"_id": node_id},
                        {"$set": {
                            "hostname": socket.gethostname(),
                            "slots": args.workers,
                            "active_slots": len(active_tasks),
                            "cores": cores,
                            "cpu_used_cores": cpu_used,
                            "ram_total_gb": round(vm.total / (1024 ** 3), 1),
                            "ram_used_gb": round(vm.used / (1024 ** 3), 1),
                            "last_seen": dt.utcnow(),
                        }},
                        upsert=True,
                    )
                except Exception:
                    pass
            if len(active_tasks) < args.workers:
                cursor = app_main.batch_collection.find({"status": "processing"}).sort("created_at", 1)
                async for bdoc in cursor:
                    if len(active_tasks) >= args.workers:
                        break
                    bid = str(bdoc["_id"])
                    urls = bdoc.get("urls") or []
                    for idx, url in enumerate(urls):
                        if len(active_tasks) >= args.workers:
                            break
                        claim_id = f"{bid}:{idx}"
                        try:
                            await claims_col.insert_one({"_id": claim_id, "created_at": dt.utcnow()})
                        except DuplicateKeyError:
                            continue
                        # Double-check not already saved by main server
                        already = await app_main.results_collection.find_one(
                            {"batch_id": bid, "processing_order": idx + 1}, {"_id": 1}
                        )
                        if already:
                            continue
                        t = asyncio.create_task(process_claimed_item(bdoc, idx, url))
                        active_tasks.add(t)
                        t.add_done_callback(active_tasks.discard)
            await asyncio.sleep(2.0)
    except KeyboardInterrupt:
        print("[Watch-DB] Stopping...")
    finally:
        if active_tasks:
            await asyncio.gather(*active_tasks, return_exceptions=True)
        app_main.executor.shutdown(wait=False)


def main():
    parser = argparse.ArgumentParser(description="Sharded burst worker for large-scale CitNow video analysis.")
    parser.add_argument("--input", default=None, help="Path to .xlsx, .csv, or .txt file of CitNow URLs")
    parser.add_argument("--watch-db", action="store_true", help="Poll MongoDB batch_jobs for web-app uploads")
    parser.add_argument("--shard", type=int, default=0, help="0-based shard index for this machine (default: 0)")
    parser.add_argument("--num-shards", type=int, default=1, help="Total number of parallel machines (default: 1)")
    parser.add_argument("--workers", type=int, default=8, help="Concurrent workers on this machine (default: 8)")
    parser.add_argument("--whisper-model", default=None, help="Whisper model size (e.g. tiny, base)")
    parser.add_argument("--lang", default="auto", help="Transcription language (default: auto)")
    parser.add_argument("--target", default="en", help="Target translation language (default: en)")
    parser.add_argument("--dealer-id", default=None, help="Dealer ID string to tag results with")
    parser.add_argument("--user-id", default="burst_worker", help="Submitted-by user ID")
    parser.add_argument("--batch-id", default=None, help="Optional batch ID tag")
    parser.add_argument("--no-skip-existing", action="store_true", help="Re-analyze even if URL already exists in MongoDB")
    parser.add_argument("--dry-run", action="store_true", help="Check counts and duplicate skipping without analyzing")
    args = parser.parse_args()

    if args.watch_db:
        asyncio.run(run_watch_db(args))
        return

    if not args.input:
        parser.error("Either --input <file> or --watch-db is required.")

    if args.shard < 0 or args.shard >= args.num_shards:
        raise ValueError(f"--shard ({args.shard}) must be between 0 and {args.num_shards - 1}")

    asyncio.run(run_burst(args))


if __name__ == "__main__":
    main()
