"""Looks for updates and applies them, one app at a time."""

import socket
import threading
import time
import zoneinfo
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from . import policy, schedule, truenas

POLL_SECONDS = 10           # between two looks at an app that is coming back up
CHECK_SECONDS = 30 * 60     # between two looks for new updates
TICK_SECONDS = 20           # how often the scheduler looks at the clock
SELF_IMAGE = "truenas-app-updater"

# Outcomes of an app in a run.
UPDATED = "updated"
REDEPLOYED = "redeployed"       # same version, moved to the newer image
PENDING = "pending"             # waits for the "Update now" button
SKIPPED = "skipped"
FAILED = "failed"
ROLLED_BACK = "rolled_back"
RESTARTING = "restarting"       # the updater's own app: the run ends when it is replaced


@dataclass
class View:
    """What the pages show; a copy, safe to read without the lock."""
    apps: list | None = None            # None until the first successful look
    updates: dict = field(default_factory=dict)     # app name -> policy.Update
    checked_at: datetime | None = None
    error: str = ""                     # why the last look failed
    auth_error: bool = False
    busy: str = ""                      # "check", "schedule" or "manual" while working
    current: str = ""                   # the app being updated
    self_name: str = ""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def find_self(apps, hostname: str) -> str:
    """The name of the app this updater runs as, or "" when it cannot be told.

    Docker names a container's host after the first 12 characters of its id, and app.query
    lists the ids of every app's containers. If the host name was changed, the only app
    running an image of this project is taken.
    """
    by_image = set()
    for app in apps:
        if len(hostname) >= 12 and any(cid.startswith(hostname) for cid in app.container_ids):
            return app.name
        if any(SELF_IMAGE in image for image in app.images):
            by_image.add(app.name)
    return by_image.pop() if len(by_image) == 1 else ""


class Runner:
    def __init__(self, store, history, connect=truenas.TrueNAS, *, hostname: str | None = None,
                 sleep=time.sleep, monotonic=time.monotonic, now=utcnow) -> None:
        self.store = store
        self.history = history
        self.connect = connect      # connect(connection settings) -> object with .session()
        self.hostname = socket.gethostname() if hostname is None else hostname
        self._sleep = sleep
        self._monotonic = monotonic
        self._now = now
        self._work = threading.Lock()       # held by the one thing talking to the NAS
        self._lock = threading.Lock()       # guards the view
        self._view = View()

    # --- what the pages read -----------------------------------------------------

    def view(self) -> View:
        with self._lock:
            return View(**{**self._view.__dict__, "updates": dict(self._view.updates)})

    def _set(self, **values) -> None:
        with self._lock:
            for name, value in values.items():
                setattr(self._view, name, value)

    def forget(self) -> None:
        """The connection changed: what was known belongs to the old one."""
        self._set(apps=None, updates={}, checked_at=None, error="", auth_error=False,
                  self_name="")

    # --- looking -------------------------------------------------------------------

    def _look(self, connection: dict):
        """(apps, updates) as the NAS reports them now."""
        updates = {}
        with self.connect(connection).session() as session:
            apps = session.apps()
            for app in apps:
                if not app.has_update:
                    continue
                try:
                    summary = session.call("app.upgrade_summary", app.name)
                except truenas.Error:
                    if not app.image_update:
                        continue
                    summary = {"upgrade_version": app.version}
                updates[app.name] = policy.classify(app, summary)
        return apps, updates

    def _refresh(self, connection) -> bool:
        if not connection:
            self.forget()
            return False
        try:
            apps, updates = self._look(connection)
        except truenas.Error as error:
            self._set(error=str(error), auth_error=isinstance(error, truenas.AuthError),
                      checked_at=self._now())
            return False
        self._set(apps=apps, updates=updates, checked_at=self._now(), error="",
                  auth_error=False, self_name=find_self(apps, self.hostname))
        return True

    def check(self) -> bool:
        """Look for updates; False when busy with something else or when the look failed."""
        if not self._work.acquire(blocking=False):
            return False
        try:
            self._set(busy="check")
            return self._refresh(self.store.get()["connection"])
        finally:
            self._set(busy="")
            self._work.release()

    # --- running -------------------------------------------------------------------

    def run(self, trigger: str, *, only: str | None = None, deadline=None) -> bool:
        """Apply updates. A scheduled run follows each app's policy and stops starting
        updates at the deadline; `only` names the one app whose button was pressed.

        False when something else is already talking to the NAS.
        """
        if not self._work.acquire(blocking=False):
            return False
        try:
            self._set(busy=trigger, current="")
            self._run(trigger, only, deadline)
            return True
        finally:
            self._set(busy="", current="")
            self._work.release()

    def _run(self, trigger, only, deadline) -> None:
        config = self.store.get()
        run = {"trigger": trigger, "started": self._now().isoformat(), "ended": None,
               "error": "", "items": []}
        self.history.save(run)
        if self._refresh(config["connection"]):
            view = self.view()
            # The updater's own app goes last: updating it replaces this very process.
            todo = sorted((app for app in view.apps if app.name in view.updates
                           and only in (None, app.name)),
                          key=lambda app: app.name == view.self_name)
            for app in todo:
                update = view.updates[app.name]
                item = {"app": app.name, **asdict(update), "outcome": "", "reason": "",
                        "text": ""}
                del item["changelog"]
                run["items"].append(item)
                item["outcome"], item["reason"] = self._plan(config, app, update, only,
                                                             deadline)
                if not item["outcome"]:
                    self._set(current=app.name)
                    if app.name == view.self_name:
                        item["outcome"] = RESTARTING
                        self.history.save(run)
                    item["outcome"], item["reason"], item["text"] = self._update(
                        config, app, update)
                    # The log holds what was done to the apps, and nothing else.
                    print("truenas-app-updater: {} {} -> {}: {}{}".format(
                        app.name, update.from_app_version or update.from_version,
                        update.to_app_version or update.to_version, item["outcome"].upper(),
                        " ({} {})".format(item["reason"], item["text"]).rstrip()
                        if item["reason"] else ""), flush=True)
                self.history.save(run)
        else:
            run["error"] = self.view().error or "not_configured"
        run["ended"] = self._now().isoformat()
        self.history.save(run)
        self._set(current="")
        self._refresh(config["connection"])

    def _plan(self, config, app, update, only, deadline):
        """(outcome, reason) for an app that is not updated now, or ("", "") to go ahead."""
        if only is not None:
            return "", ""
        settings = config["apps"]
        decision = policy.decide(policy.policy_of(settings, app.name), update.kind)
        if decision == policy.SKIP:
            return SKIPPED, "ignored"
        if settings["only_running"] and not app.running:
            return SKIPPED, "stopped"
        if decision == policy.PENDING:
            return PENDING, "major" if update.kind == policy.MAJOR else "notify"
        if deadline is not None and self._now() >= deadline:
            return SKIPPED, "window"
        return "", ""

    def _update(self, config, app, update):
        """(outcome, reason, text of the NAS) of updating one app."""
        safety = config["safety"]
        nas = self.connect(config["connection"])
        outcome = UPDATED
        try:
            with nas.session() as session:
                try:
                    if safety["snapshot_hostpaths"]:
                        session.call("app.upgrade", app.name, {"snapshot_hostpaths": True},
                                     job=True)
                    else:
                        session.call("app.upgrade", app.name, job=True)
                except truenas.Error as error:
                    # Apps that share an image tag: updating the first one clears the
                    # "newer image" mark of all of them, and the others then answer this.
                    if not (app.image_update and "No upgrade available" in str(error)):
                        raise
                    session.call("app.redeploy", app.name, job=True)
                    outcome = REDEPLOYED
        except truenas.Error as error:
            return FAILED, "error", str(error)

        if not app.running:             # it was stopped before, and stays as TrueNAS left it
            return outcome, "", ""
        timeout = safety["start_timeout"]
        state = self._wait_running(nas, app.name, timeout)
        if state == "RUNNING":
            return outcome, "", ""
        if not safety["auto_rollback"] or update.kind == policy.IMAGE:
            return FAILED, "not_running", state
        try:
            with nas.session() as session:
                if update.from_version not in session.call("app.rollback_versions", app.name):
                    return FAILED, "no_rollback", state
                session.call("app.rollback", app.name, {
                    "app_version": update.from_version, "rollback_snapshot": True}, job=True)
        except truenas.Error as error:
            return FAILED, "rollback_failed", str(error)
        state = self._wait_running(nas, app.name, timeout)
        if state == "RUNNING":
            return ROLLED_BACK, "", ""
        return ROLLED_BACK, "not_running", state

    def _wait_running(self, nas, name: str, timeout: float) -> str:
        """The app's state once it runs, or its last state when the time is over.

        A connection of its own for each look: a long-lived one may be dropped by the NAS.
        An app left stopped is started once.
        """
        deadline = self._monotonic() + timeout
        state, started = "UNKNOWN", False
        while True:
            try:
                with nas.session() as session:
                    app = session.app(name)
                    state = app.state if app else "UNKNOWN"
                    if state == "STOPPED" and not started:
                        started = True
                        session.call("app.start", name, job=True)
                        continue
            except truenas.Error:
                pass
            if state == "RUNNING" or self._monotonic() >= deadline:
                return state
            self._sleep(POLL_SECONDS)


class Scheduler:
    """Starts the scheduled runs and looks for updates now and then."""

    def __init__(self, store, runner, now=utcnow) -> None:
        self.store = store
        self.runner = runner
        self._now = now
        self._key = None
        self._planned = None
        self._checked = None

    @staticmethod
    def plan(config: dict, now: datetime):
        """The next scheduled start after `now`, or None when nothing is scheduled."""
        settings = config["schedule"]
        if not settings["enabled"] or not config["connection"]:
            return None
        zone = zoneinfo.ZoneInfo(config["timezone"])
        return schedule.next_start(now.astimezone(zone), settings["days"],
                                   schedule.parse_time(settings["start"]))

    def tick(self) -> None:
        config = self.store.get()
        now = self._now()
        settings = config["schedule"]
        key = (settings["enabled"], tuple(settings["days"]), settings["start"],
               config["timezone"], bool(config["connection"]))
        if key != self._key:            # first tick, or the schedule was changed
            self._key = key
            self._planned = self.plan(config, now)
        if self._planned and now >= self._planned:
            planned, self._planned = self._planned, self.plan(config, now)
            if schedule.missed(planned, now):
                print("truenas-app-updater: the run of {:%Y-%m-%d %H:%M} was missed and is "
                      "not made up for".format(planned), flush=True)
            else:
                end = schedule.window_end(planned, schedule.parse_time(settings["end"]))
                self.runner.run("schedule", deadline=end)
                self._checked = self._now()
                return
        if config["connection"] and (
                self._checked is None
                or (now - self._checked).total_seconds() >= CHECK_SECONDS):
            self._checked = now
            self.runner.check()

    def loop(self, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                self.tick()
            except Exception as error:      # never let one bad tick end the schedule
                print("truenas-app-updater: scheduler error: %r" % error, flush=True)
            stop.wait(TICK_SECONDS)
