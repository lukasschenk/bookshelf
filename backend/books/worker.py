"""Background processing of uploaded scans.

The database is the queue: an upload creates a Scan with status "pending", and a worker claims
pending scans one at a time (an atomic UPDATE pending -> processing, so several workers or web
processes never run the same scan twice). Because the state lives in the DB, scans that were queued
when the server stopped are picked up again on the next start.

Scans are processed one after another: OCR is CPU-heavy and the model isn't thread-safe, and
running several scans at once wouldn't finish them faster on one machine anyway.
"""

from __future__ import annotations

import logging
import threading
from datetime import timedelta

from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone

from .models import Scan
from .services import run_scan

logger = logging.getLogger(__name__)

# A scan stuck in "processing" this long belongs to a worker that died (crash, restart).
STALE_AFTER = timedelta(minutes=15)
IDLE_POLL_SECONDS = 30

_wakeup = threading.Event()
_thread: threading.Thread | None = None
_thread_lock = threading.Lock()


def claim_next() -> Scan | None:
    """Atomically take the oldest pending scan, or None if there is nothing to do."""
    for scan_id in Scan.objects.filter(status=Scan.Status.PENDING).order_by("created_at").values_list("id", flat=True)[:10]:
        claimed = Scan.objects.filter(pk=scan_id, status=Scan.Status.PENDING).update(
            status=Scan.Status.PROCESSING, started_at=timezone.now(), error=""
        )
        if claimed:
            return Scan.objects.get(pk=scan_id)
    return None


def requeue_stale() -> int:
    """Put scans whose worker disappeared back into the queue."""
    n = Scan.objects.filter(
        status=Scan.Status.PROCESSING, started_at__lt=timezone.now() - STALE_AFTER
    ).update(status=Scan.Status.PENDING, started_at=None)
    if n:
        logger.warning("Re-queued %d stale scan(s)", n)
    return n


def process_pending(limit: int | None = None) -> int:
    """Process pending scans until the queue is empty (or `limit` reached). Returns how many ran."""
    done = 0
    while limit is None or done < limit:
        scan = claim_next()
        if scan is None:
            break
        logger.info("Processing scan %s", scan.pk)
        run_scan(scan)
        done += 1
    return done


def run_forever(stop: threading.Event | None = None) -> None:
    """Worker loop used by the background thread and by `manage.py scan_worker`."""
    stop = stop or threading.Event()
    while not stop.is_set():
        try:
            close_old_connections()
            requeue_stale()
            if not process_pending():
                _wakeup.wait(IDLE_POLL_SECONDS)
                _wakeup.clear()
        except Exception:  # never let the worker die; log and retry
            logger.exception("Scan worker error")
            stop.wait(5)
        finally:
            close_old_connections()


def notify() -> None:
    """Called after an upload: make sure a worker will pick the new scan up."""
    mode = settings.SCAN_WORKER
    if mode == "sync":
        process_pending()
    elif mode == "thread":
        _ensure_thread()
        _wakeup.set()
    # "external": the separate scan_worker process polls the database.


def _ensure_thread() -> None:
    global _thread
    with _thread_lock:
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=run_forever, name="scan-worker", daemon=True)
            _thread.start()
