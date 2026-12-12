"""Settings kept in <data>/config.json and past runs kept in <data>/history.json."""

import copy
import json
import os
import threading
import zoneinfo
from pathlib import Path

from . import policy, schedule, truenas

MAX_RUNS = 200
MIN_TIMEOUT, MAX_TIMEOUT = 60, 3600

DEFAULTS = {
    "apps": {
        "default_policy": policy.NOTIFY,    # for apps installed after the last save
        "only_running": True,               # stopped apps are left alone
        "policies": {},                     # app name -> policy
    },
    "schedule": {
        "enabled": False,
        "days": [0, 1, 2, 3, 4, 5, 6],      # Monday is 0
        "start": "03:00",
        "end": "06:00",                     # no update starts after this
    },
    "safety": {
        "snapshot_hostpaths": False,
        "auto_rollback": False,
        "start_timeout": 600,               # seconds an app may take to be running again
    },
}


def default_config() -> dict:
    config = {"version": 1, "connection": None, "timezone": "UTC"}
    config.update(copy.deepcopy(DEFAULTS))
    return config


def _write(path: Path, data) -> None:
    """Replace the file in one step, readable by its owner only (it may hold the API key)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


class Store:
    def __init__(self, data_dir: str) -> None:
        self.path = Path(data_dir) / "config.json"
        self._lock = threading.RLock()
        self._config = self._load()

    def _load(self) -> dict:
        config = default_config()
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            saved = {}
        for key, value in saved.items():
            if key in DEFAULTS and isinstance(value, dict):
                config[key].update(value)       # settings added by a newer version keep
            else:                               # their defaults
                config[key] = value
        return config

    def get(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._config)

    def update(self, change) -> dict:
        """Apply change(config) to a copy and save it; nothing changes if either step fails."""
        with self._lock:
            config = copy.deepcopy(self._config)
            change(config)
            _write(self.path, config)
            self._config = config
            return copy.deepcopy(config)

    def erase(self) -> None:
        with self._lock:
            self.path.unlink(missing_ok=True)
            self._config = self._load()


class History:
    """The runs, oldest first. A run is saved again as it advances."""

    def __init__(self, data_dir: str) -> None:
        self.path = Path(data_dir) / "history.json"
        self._lock = threading.RLock()
        try:
            self._runs = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            self._runs = []

    def runs(self) -> list:
        with self._lock:
            return copy.deepcopy(self._runs)

    def save(self, run: dict) -> None:
        """Add the run, or replace the stored one that has the same id."""
        with self._lock:
            if "id" not in run:
                run["id"] = 1 + max((r["id"] for r in self._runs), default=0)
            runs = [r for r in self._runs if r["id"] != run["id"]]
            runs.append(copy.deepcopy(run))
            runs.sort(key=lambda r: r["id"])
            self._runs = runs[-MAX_RUNS:]
            _write(self.path, self._runs)

    def erase(self) -> None:
        with self._lock:
            self.path.unlink(missing_ok=True)
            self._runs = []


# --- validation ------------------------------------------------------------------
# Each check returns (clean value, errors); errors maps a form field to an i18n key.

def check_connection(form: dict, current: dict | None):
    """The API key is write-only: an empty field keeps the stored one."""
    errors = {}
    connection = {
        "url": form.get("url", "").strip().rstrip("/"),
        "username": form.get("username", "").strip(),
        "api_key": form.get("api_key", "").strip() or (current or {}).get("api_key", ""),
        "verify_tls": form.get("verify_tls") == "on",
    }
    try:
        truenas.websocket_uri(connection["url"])
    except ValueError:
        errors["url"] = "err.url"
    if not connection["username"]:
        errors["username"] = "err.required"
    if not connection["api_key"]:
        errors["api_key"] = "err.required"
    return (None, errors) if errors else (connection, {})


def check_apps(form: dict, names: list):
    """names are the apps shown in the form; choices for other apps are kept as they were."""
    errors = {}
    default = form.get("default_policy", "")
    if default not in policy.POLICIES:
        errors["default_policy"] = "err.choice"
    chosen = {}
    for name in names:
        value = form.get("policy-" + name, "")
        if value in policy.POLICIES:
            chosen[name] = value
        else:
            errors["_"] = "err.choice"
    if errors:
        return None, errors
    return {"default_policy": default, "only_running": form.get("only_running") == "on",
            "chosen": chosen}, {}


def check_schedule(form: dict):
    errors = {}
    days = sorted({int(day) for day in form.get("days", []) if day in set("0123456")})
    clean = {"enabled": form.get("enabled") == "on", "days": days}
    for name in ("start", "end"):
        try:
            clean[name] = schedule.parse_time(form.get(name, "")).strftime("%H:%M")
        except ValueError:
            errors[name] = "err.time"
    if clean["enabled"] and not days:
        errors["days"] = "err.days"
    zone, zone_errors = check_timezone(form.get("timezone", ""))
    errors.update(zone_errors)
    return (None, None, errors) if errors else (clean, zone, {})


def check_timezone(name: str):
    name = name.strip()
    try:
        zoneinfo.ZoneInfo(name)
    except (KeyError, ValueError, OSError):     # unknown name, or not a name at all
        return None, {"timezone": "err.timezone"}
    return name, {}


def check_safety(form: dict):
    errors = {}
    clean = {"snapshot_hostpaths": form.get("snapshot_hostpaths") == "on",
             "auto_rollback": form.get("auto_rollback") == "on"}
    try:
        clean["start_timeout"] = int(form.get("start_timeout", "").strip())
        if not MIN_TIMEOUT <= clean["start_timeout"] <= MAX_TIMEOUT:
            raise ValueError
    except ValueError:
        errors["start_timeout"] = "err.timeout"
    return (None, errors) if errors else (clean, {})
