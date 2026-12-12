"""A simulated NAS for --demo: the pages and the runs work without a TrueNAS.

It answers the same calls the updater makes to the real middleware.
"""

import contextlib
import copy
import threading
import time

from . import truenas

CONNECTION = {"url": "https://nas.example", "username": "updater", "api_key": "demo",
              "verify_tls": False}

# name, state, catalog version, app version, newer catalog version, newer app version,
# newer image, behaviour of the update
_APPS = (
    ("bazarr", "RUNNING", "1.3.22", "1.6.2", "1.3.23", "1.6.3", False, ""),
    ("emby", "RUNNING", "1.4.10", "4.9.1.80", "1.4.11", "4.9.1.80", False, ""),
    ("home-assistant", "RUNNING", "1.5.40", "2026.11.3", "1.5.44", "2026.12.1", False, ""),
    ("jellyfin", "RUNNING", "1.3.30", "10.11.4", "", "", False, ""),
    ("nextcloud", "RUNNING", "2.1.18", "31.0.9", "2.2.0", "32.0.1", False, ""),
    ("pihole", "RUNNING", "1.2.9", "2026.10.0", "", "", True, ""),
    ("qbittorrent", "STOPPED", "1.2.31", "5.1.2", "1.2.33", "5.1.4", False, ""),
    ("radarr", "RUNNING", "1.2.25", "5.27.5", "1.2.26", "5.28.0", False, "crash"),
    ("sonarr", "RUNNING", "1.2.20", "4.0.15", "", "", False, ""),
    ("truenas-app-updater", "RUNNING", "1.0.0", "1.0.0", "", "", True, ""),
)
CHANGELOG = ("## What changed\n\n- New major version of the application.\n"
             "- The database is migrated on the first start and cannot be opened by the "
             "previous version afterwards.\n- See the release notes of the project.")


class DemoNAS:
    """Kept in memory; `speed` shortens the pretended work in the tests."""

    def __init__(self, speed: float = 1.0) -> None:
        self.speed = speed
        self._lock = threading.Lock()
        self.apps = {}
        for name, state, version, app_version, new, new_app, image, behaviour in _APPS:
            self.apps[name] = {
                "name": name, "state": state, "version": version, "app_version": app_version,
                "new": new, "new_app": new_app, "image": image, "behaviour": behaviour,
                "previous": None,
            }

    def __call__(self, connection: dict):        # stands where truenas.TrueNAS stands
        return self

    @contextlib.contextmanager
    def session(self):
        yield _Session(self)

    def entry(self, app: dict) -> dict:
        return {
            "name": app["name"], "id": app["name"], "state": app["state"],
            "version": app["version"], "metadata": {"app_version": app["app_version"]},
            "upgrade_available": bool(app["new"]) or app["image"],
            "image_updates_available": app["image"],
            "custom_app": app["name"] == "truenas-app-updater",
            "active_workloads": {"container_details": [
                {"id": "demo-" + app["name"], "image": "example/{}:latest".format(app["name"])}
            ]},
        }

    def work(self, seconds: float) -> None:
        time.sleep(seconds * self.speed)


class _Session(truenas.Session):
    def __init__(self, nas: DemoNAS) -> None:
        self.nas = nas

    def call(self, method: str, *args, job: bool = False):
        nas = self.nas
        if method == "app.query":
            with nas._lock:
                entries = [nas.entry(app) for app in nas.apps.values()]
            if args:
                entries = [e for e in entries if e["name"] == args[0][0][2]]
            return copy.deepcopy(entries)
        with nas._lock:
            app = nas.apps.get(args[0])
        if app is None:
            raise truenas.Error("app {!r} does not exist".format(args[0]))
        if method == "app.upgrade_summary":
            if not app["new"]:
                return {"upgrade_version": app["version"],
                        "upgrade_human_version": "{app_version}_{version}".format(**app),
                        "changelog": "Image updates are available for this app"}
            major = app["new_app"].split(".")[0] != app["app_version"].split(".")[0]
            return {"upgrade_version": app["new"],
                    "upgrade_human_version": "{new_app}_{new}".format(**app),
                    "changelog": CHANGELOG if major else ""}
        if method == "app.upgrade":
            if not (app["new"] or app["image"]):
                raise truenas.Error("No upgrade available for {!r}".format(app["name"]))
            was_running = app["state"] == "RUNNING"
            app["state"] = "DEPLOYING"
            nas.work(4)
            with nas._lock:
                if app["new"]:
                    app["previous"] = (app["version"], app["app_version"])
                    app["version"], app["app_version"] = app["new"], app["new_app"]
                app["new"], app["new_app"], app["image"] = "", "", False
                crashed = app["behaviour"] == "crash"
                app["state"] = "CRASHED" if crashed else "RUNNING" if was_running else "STOPPED"
            return None
        if method == "app.rollback_versions":
            return [app["previous"][0]] if app["previous"] else []
        if method == "app.rollback":
            app["state"] = "DEPLOYING"
            nas.work(3)
            with nas._lock:
                app["new"], app["new_app"] = app["version"], app["app_version"]
                app["version"], app["app_version"] = app["previous"]
                app["previous"] = None
                app["state"] = "RUNNING"
            return None
        if method in ("app.start", "app.redeploy"):
            nas.work(2)
            app["state"] = "RUNNING"
            return None
        raise truenas.Error("the demo does not answer {}".format(method))
