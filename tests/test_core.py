"""Policy, schedule, store and the runs, against a simulated NAS."""

import contextlib
import tempfile
import unittest
import zoneinfo
from datetime import datetime, time, timedelta, timezone

from truenas_app_updater import demo, policy, runner, schedule, store, truenas

SP = zoneinfo.ZoneInfo("America/Sao_Paulo")


def app(version="1.3.22", app_version="1.6.2", **more):
    return truenas.App(name="x", state="RUNNING", version=version, app_version=app_version,
                       upgrade_available=True, image_update=False, custom=False, **more)


def summary(version, human):
    return {"upgrade_version": version, "upgrade_human_version": human, "changelog": "notes"}


class PolicyTest(unittest.TestCase):
    def test_kinds(self):
        cases = (
            (summary("1.3.22", "1.6.2_1.3.22"), policy.IMAGE),
            (summary("1.3.23", "1.6.2_1.3.23"), policy.CATALOG),
            (summary("1.3.23", "1.6.9_1.3.23"), policy.MINOR),
            (summary("1.4.0", "2.0.0_1.4.0"), policy.MAJOR),
            (summary("1.4.0", "nightly_1.4.0"), policy.MAJOR),     # cannot be compared
        )
        for answer, kind in cases:
            self.assertEqual(policy.classify(app(), answer).kind, kind, answer)

    def test_versions_with_prefix_and_underscore(self):
        update = policy.classify(app(app_version="v2.14.1"), summary("1.3.23", "v2.15.0_1.3.23"))
        self.assertEqual((update.kind, update.to_app_version), (policy.MINOR, "v2.15.0"))
        self.assertEqual(policy.app_version_of("1.0_beta_1.3.23", "1.3.23"), "1.0_beta")

    def test_changelog_only_for_version_changes(self):
        self.assertEqual(policy.classify(app(), summary("1.3.22", "1.6.2_1.3.22")).changelog, "")
        self.assertEqual(policy.classify(app(), summary("1.4.0", "2.0.0_1.4.0")).changelog,
                         "notes")

    def test_decisions(self):
        self.assertEqual(policy.decide(policy.AUTO, policy.MINOR), policy.APPLY)
        self.assertEqual(policy.decide(policy.AUTO, policy.IMAGE), policy.APPLY)
        self.assertEqual(policy.decide(policy.AUTO, policy.MAJOR), policy.PENDING)
        self.assertEqual(policy.decide(policy.ALWAYS, policy.MAJOR), policy.APPLY)
        self.assertEqual(policy.decide(policy.NOTIFY, policy.IMAGE), policy.PENDING)
        self.assertEqual(policy.decide(policy.IGNORE, policy.MAJOR), policy.SKIP)


class ScheduleTest(unittest.TestCase):
    def test_next_start(self):
        saturday = datetime(2026, 12, 12, 14, 0, tzinfo=SP)
        three = time(3, 0)
        self.assertEqual(schedule.next_start(saturday, range(7), three),
                         datetime(2026, 12, 13, 3, 0, tzinfo=SP))
        self.assertEqual(schedule.next_start(saturday, [0], three),           # Monday
                         datetime(2026, 12, 14, 3, 0, tzinfo=SP))
        self.assertEqual(schedule.next_start(saturday, [5], time(15, 0)),     # later today
                         datetime(2026, 12, 12, 15, 0, tzinfo=SP))
        self.assertEqual(schedule.next_start(saturday, [5], time(14, 0)),     # not "now"
                         datetime(2026, 12, 19, 14, 0, tzinfo=SP))
        self.assertIsNone(schedule.next_start(saturday, [], three))

    def test_window_end(self):
        start = datetime(2026, 12, 13, 3, 0, tzinfo=SP)
        self.assertEqual(schedule.window_end(start, time(6, 0)),
                         datetime(2026, 12, 13, 6, 0, tzinfo=SP))
        self.assertEqual(schedule.window_end(start.replace(hour=23), time(2, 0)),
                         datetime(2026, 12, 14, 2, 0, tzinfo=SP))

    def test_parse_time(self):
        self.assertEqual(schedule.parse_time("03:30"), time(3, 30))
        for bad in ("", "3", "25:00", "03:5", "ab:cd"):
            with self.assertRaises(ValueError):
                schedule.parse_time(bad)


class StoreTest(unittest.TestCase):
    def test_connection(self):
        form = {"url": "http://10.0.0.1", "username": "u", "api_key": "k"}
        self.assertEqual(store.check_connection(form, None)[1], {"url": "err.url"})
        form["url"] = "https://10.0.0.1/"
        clean, errors = store.check_connection({**form, "api_key": ""}, {"api_key": "old"})
        self.assertEqual(errors, {})
        self.assertEqual((clean["url"], clean["api_key"]), ("https://10.0.0.1", "old"))
        self.assertEqual(store.check_connection({**form, "api_key": ""}, None)[1],
                         {"api_key": "err.required"})

    def test_settings_survive_a_restart(self):
        with tempfile.TemporaryDirectory() as data:
            store.Store(data).update(lambda c: c["apps"].__setitem__("default_policy", "auto"))
            again = store.Store(data).get()
            self.assertEqual(again["apps"]["default_policy"], "auto")
            self.assertTrue(again["apps"]["only_running"])       # defaults are kept

    def test_schedule_needs_a_day(self):
        form = {"enabled": "on", "days": [], "start": "03:00", "end": "06:00",
                "timezone": "America/Sao_Paulo"}
        self.assertEqual(store.check_schedule(form)[2], {"days": "err.days"})
        clean, zone, errors = store.check_schedule({**form, "days": ["6", "0", "x"]})
        self.assertEqual((clean["days"], zone, errors), ([0, 6], "America/Sao_Paulo", {}))


class Clock:
    """Time that only moves when something sleeps."""

    def __init__(self):
        self.seconds = 0.0
        self.moment = datetime(2026, 12, 13, 6, 0, tzinfo=timezone.utc)

    def sleep(self, seconds):
        self.seconds += seconds

    def monotonic(self):
        return self.seconds

    def now(self):
        return self.moment + timedelta(seconds=self.seconds)


class RunTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.store = store.Store(self.dir.name)
        self.history = store.History(self.dir.name)
        self.nas = demo.DemoNAS(speed=0)
        self.clock = Clock()
        self.store.update(lambda c: c.__setitem__("connection", dict(demo.CONNECTION)))
        self.store.update(lambda c: c["apps"].__setitem__("default_policy", policy.AUTO))
        self.runner = runner.Runner(
            self.store, self.history, self.nas, hostname="demo-truenas-app-updater",
            sleep=self.clock.sleep, monotonic=self.clock.monotonic, now=self.clock.now)

    def outcomes(self):
        return {item["app"]: (item["outcome"], item["reason"])
                for item in self.history.runs()[-1]["items"]}

    def test_scheduled_run_follows_the_policies(self):
        self.store.update(lambda c: c["apps"]["policies"].update(
            {"emby": policy.IGNORE, "bazarr": policy.NOTIFY, "sonarr": policy.ALWAYS}))
        self.assertTrue(self.runner.run("schedule"))
        self.assertEqual(self.outcomes(), {
            "bazarr": (runner.PENDING, "notify"),
            "emby": (runner.SKIPPED, "ignored"),
            "home-assistant": (runner.UPDATED, ""),
            "nextcloud": (runner.PENDING, "major"),
            "pihole": (runner.UPDATED, ""),
            "qbittorrent": (runner.SKIPPED, "stopped"),
            "radarr": (runner.FAILED, "not_running"),
            "truenas-app-updater": (runner.UPDATED, ""),
        })
        run = self.history.runs()[-1]
        self.assertEqual(run["items"][-1]["app"], "truenas-app-updater")    # itself, last
        self.assertIsNotNone(run["ended"])
        self.assertEqual(self.nas.apps["home-assistant"]["app_version"], "2026.12.1")
        self.assertEqual(self.nas.apps["nextcloud"]["app_version"], "31.0.9")
        view = self.runner.view()
        self.assertEqual(set(view.updates), {"bazarr", "emby", "nextcloud", "qbittorrent"})
        self.assertEqual(view.busy, "")

    def test_rollback_when_the_app_does_not_come_back(self):
        self.store.update(lambda c: c["safety"].__setitem__("auto_rollback", True))
        self.runner.run("manual", only="radarr")
        self.assertEqual(self.outcomes(), {"radarr": (runner.ROLLED_BACK, "")})
        self.assertEqual(self.nas.apps["radarr"]["app_version"], "5.27.5")
        self.assertEqual(self.nas.apps["radarr"]["state"], "RUNNING")

    def test_always_applies_a_major_version(self):
        self.store.update(lambda c: c["apps"]["policies"].update(
            {"nextcloud": policy.ALWAYS}))
        self.runner.run("schedule")
        self.assertEqual(self.outcomes()["nextcloud"], (runner.UPDATED, ""))
        self.assertEqual(self.nas.apps["nextcloud"]["app_version"], "32.0.1")

    def test_nothing_starts_after_the_window(self):
        self.runner.run("schedule", deadline=self.clock.now() - timedelta(minutes=1))
        outcomes = self.outcomes()
        self.assertEqual(outcomes["home-assistant"], (runner.SKIPPED, "window"))
        self.assertEqual(outcomes["nextcloud"], (runner.PENDING, "major"))
        self.assertNotIn(runner.UPDATED, [outcome for outcome, _ in outcomes.values()])

    def test_the_button_updates_whatever_the_policy(self):
        self.runner.run("manual", only="nextcloud")
        self.assertEqual(self.outcomes(), {"nextcloud": (runner.UPDATED, "")})
        self.runner.run("manual", only="qbittorrent")       # stopped: updated, left stopped
        self.assertEqual(self.outcomes(), {"qbittorrent": (runner.UPDATED, "")})
        self.assertEqual(self.nas.apps["qbittorrent"]["state"], "STOPPED")

    def test_a_stopped_app_is_started_once(self):
        calls = []
        nas = self.nas

        class Session(demo._Session):
            def call(self, method, *args, job=False):
                calls.append(method)
                if method == "app.upgrade":
                    super().call(method, *args, job=job)
                    nas.apps[args[0]]["state"] = "STOPPED"
                    return None
                return super().call(method, *args, job=job)

        nas.session = contextlib.contextmanager(lambda: (yield Session(nas)))
        self.runner.run("manual", only="bazarr")
        self.assertEqual(self.outcomes(), {"bazarr": (runner.UPDATED, "")})
        self.assertEqual(calls.count("app.start"), 1)

    def test_app_sharing_an_image_is_redeployed(self):
        calls = []
        nas = self.nas

        class Session(demo._Session):
            def call(self, method, *args, job=False):
                calls.append(method)
                if method == "app.upgrade":
                    raise truenas.Error("[EFAULT] No upgrade available for 'pihole'")
                return super().call(method, *args, job=job)

        nas.session = contextlib.contextmanager(lambda: (yield Session(nas)))
        self.runner.run("manual", only="pihole")
        self.assertEqual(self.outcomes(), {"pihole": (runner.REDEPLOYED, "")})
        self.assertIn("app.redeploy", calls)
        self.runner.run("manual", only="bazarr")            # no newer image: a real failure
        self.assertEqual(self.outcomes()["bazarr"][0], runner.FAILED)

    def test_unreachable_nas_is_recorded(self):
        def refuse(connection):
            raise truenas.Error("connection refused")
        self.runner.connect = refuse
        self.runner.run("schedule")
        run = self.history.runs()[-1]
        self.assertEqual((run["error"], run["items"]), ("connection refused", []))
        self.assertEqual(self.runner.view().error, "connection refused")

    def test_only_one_thing_at_a_time(self):
        self.runner._work.acquire()
        self.assertFalse(self.runner.run("schedule"))
        self.assertFalse(self.runner.check())
        self.assertEqual(self.history.runs(), [])


class SchedulerTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.store = store.Store(self.dir.name)
        self.runs = []
        outer = self

        class Recorder:
            def run(self, trigger, deadline=None):
                outer.runs.append((trigger, deadline))

            def check(self):
                pass

        self.now = datetime(2026, 12, 12, 14, 0, tzinfo=SP)
        self.scheduler = runner.Scheduler(self.store, Recorder(), now=lambda: self.now)

        def change(config):
            config["connection"] = dict(demo.CONNECTION)
            config["timezone"] = "America/Sao_Paulo"
            config["schedule"].update(enabled=True, start="03:00", end="06:00")
        self.store.update(change)

    def test_runs_at_the_time_and_not_at_start(self):
        self.scheduler.tick()
        self.assertEqual(self.runs, [])                     # nothing when it starts
        self.now = datetime(2026, 12, 13, 2, 59, 50, tzinfo=SP)
        self.scheduler.tick()
        self.assertEqual(self.runs, [])
        self.now = datetime(2026, 12, 13, 3, 0, 10, tzinfo=SP)
        self.scheduler.tick()
        self.assertEqual(self.runs, [("schedule", datetime(2026, 12, 13, 6, 0, tzinfo=SP))])
        self.scheduler.tick()
        self.assertEqual(len(self.runs), 1)                 # once

    def test_a_missed_start_is_lost(self):
        self.scheduler.tick()
        self.now = datetime(2026, 12, 13, 4, 30, tzinfo=SP)     # was off at 03:00
        self.scheduler.tick()
        self.assertEqual(self.runs, [])
        self.now = datetime(2026, 12, 14, 3, 0, 5, tzinfo=SP)
        self.scheduler.tick()
        self.assertEqual(len(self.runs), 1)

    def test_switched_off(self):
        self.store.update(lambda c: c["schedule"].__setitem__("enabled", False))
        self.scheduler.tick()
        self.now = datetime(2026, 12, 13, 3, 0, 5, tzinfo=SP)
        self.scheduler.tick()
        self.assertEqual(self.runs, [])


if __name__ == "__main__":
    unittest.main()
