#!/usr/bin/env python3
"""APScheduler background scheduler for automatic monitor checks."""

import logging
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger(__name__)

_scheduler = BackgroundScheduler(daemon=True)


def start(monitors: list):
    """Start the scheduler and queue all active monitors."""
    if not _scheduler.running:
        _scheduler.start()
    for m in monitors:
        if m.get("active"):
            _schedule(m)


def schedule_monitor(monitor: dict):
    """Add or replace a monitor's scheduled job."""
    if not _scheduler.running:
        _scheduler.start()
    _schedule(monitor)


def unschedule_monitor(monitor_id: str):
    """Remove a monitor's scheduled job (silently ignores if not found)."""
    try:
        _scheduler.remove_job(f"mon_{monitor_id}")
    except Exception:
        pass


def _schedule(monitor: dict):
    freq = max(1, int(monitor.get("frequency", 1)))
    _scheduler.add_job(
        _run_check,
        trigger=IntervalTrigger(hours=freq),
        args=[monitor["id"]],
        id=f"mon_{monitor['id']}",
        replace_existing=True,
        misfire_grace_time=300,
    )
    logger.info("Scheduled monitor '%s' every %dh", monitor["name"], freq)


def _run_check(monitor_id: str):
    """Execute one monitor scan cycle — called by APScheduler."""
    # Lazy imports to avoid circular dependency at module load time
    import monitors as mon_store
    from monitor_core import run_monitor
    from email_alerts import send_monitor_alert

    monitor = mon_store.get_monitor(monitor_id)
    if not monitor or not monitor.get("active"):
        return

    name = monitor["name"]
    logger.info("Running scheduled check for: %s", name)

    try:
        data = run_monitor(name)
        current_urls = {r["url"] for r in data.get("results", [])}
        old_urls = set(monitor.get("last_result_urls", []))

        new_results = [r for r in data["results"] if r["url"] not in old_urls]
        n_new = len(new_results)

        now_iso = datetime.now(timezone.utc).isoformat()
        mon_store.update_monitor(
            monitor_id,
            last_checked=now_iso,
            last_result_urls=list(current_urls)[:300],
        )

        if n_new == 0:
            logger.info("No new results for: %s", name)
            return

        if n_new >= 10:
            level = "HIGH"
        elif n_new >= 4:
            level = "MEDIUM"
        else:
            level = "LOW"

        # LOW: send at most once per 24 h to avoid noise
        if level == "LOW":
            last_sent = monitor.get("last_email_sent")
            if last_sent:
                try:
                    last_dt = datetime.fromisoformat(last_sent)
                    if last_dt.tzinfo is None:
                        last_dt = last_dt.replace(tzinfo=timezone.utc)
                    if (datetime.now(timezone.utc) - last_dt).total_seconds() < 86400:
                        logger.info("Skipping LOW alert for %s (< 24h since last)", name)
                        return
                except Exception:
                    pass

        ok, msg = send_monitor_alert(name, new_results, level)
        if ok:
            mon_store.update_monitor(monitor_id, last_email_sent=now_iso)
        logger.info("Alert for '%s' (level=%s, new=%d): %s", name, level, n_new, msg)

    except Exception as e:
        logger.error("Check failed for monitor %s: %s", monitor_id, e)
