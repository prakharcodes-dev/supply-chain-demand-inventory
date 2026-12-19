"""Single-process training queue with durable status and duplicate detection."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import logging
from uuid import uuid4
from backend.database import store

log = logging.getLogger("uvicorn.error")
pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="training")

def submit(request, execute):
    fingerprint = sha256(json.dumps({"pipeline_version":2,"request":request}, sort_keys=True).encode()).hexdigest()
    key, created = store.create_job(str(uuid4()), fingerprint, request)
    if created:
        def work():
            try:
                store.update_job(key, "running")
                result = execute()
                store.update_job(key, "completed", result=result)
            except Exception:
                log.exception(json.dumps({"event":"training_failed", "job_id":key}))
                store.update_job(key, "failed", error="Training failed. Check the server logs for details.")
        pool.submit(work)
    return store.get_job(key)
