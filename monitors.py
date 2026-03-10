#!/usr/bin/env python3
"""Monitor state management — load/save to monitors.json"""

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from typing import Optional

MONITORS_FILE = "monitors.json"
_lock = threading.Lock()


def _load() -> list:
    if not os.path.exists(MONITORS_FILE):
        return []
    try:
        with open(MONITORS_FILE) as f:
            return json.load(f)
    except Exception:
        return []


def _save(monitors: list):
    with open(MONITORS_FILE, "w") as f:
        json.dump(monitors, f, indent=2, ensure_ascii=False)


def list_monitors() -> list:
    with _lock:
        return _load()


def get_monitor(monitor_id: str) -> Optional[dict]:
    with _lock:
        for m in _load():
            if m["id"] == monitor_id:
                return m
    return None


def add_monitor(name: str, frequency: int) -> dict:
    with _lock:
        monitors = _load()
        m = {
            "id": str(uuid.uuid4()),
            "name": name.strip(),
            "frequency": int(frequency),
            "active": True,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "last_checked": None,
            "last_result_urls": [],
            "last_email_sent": None,
        }
        monitors.append(m)
        _save(monitors)
        return m


def update_monitor(monitor_id: str, **kwargs):
    with _lock:
        monitors = _load()
        for m in monitors:
            if m["id"] == monitor_id:
                m.update(kwargs)
                break
        _save(monitors)


def delete_monitor(monitor_id: str) -> bool:
    with _lock:
        monitors = _load()
        new_list = [m for m in monitors if m["id"] != monitor_id]
        if len(new_list) == len(monitors):
            return False
        _save(new_list)
        return True
