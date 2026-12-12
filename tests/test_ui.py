"""The pages, through a real HTTP server on a free port, against a simulated NAS."""

import http.client
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.parse import urlencode

from truenas_app_updater import demo, i18n, runner, store, web

SOURCES = Path(web.__file__).parent
SECRET = "1-topsecretkeyvalue"


class UITest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.store = store.Store(self.dir.name)
        self.history = store.History(self.dir.name)
        self.nas = demo.DemoNAS(speed=0)
        self.runner = runner.Runner(self.store, self.history, self.nas, hostname="none",
                                    sleep=lambda seconds: None,
                                    monotonic=iter(range(0, 10**9, 400)).__next__)
        self.app = web.App(self.store, self.history, self.runner, connect=self.nas)
        self.server = web.make_server("127.0.0.1", 0, self.app)
        self.host = "127.0.0.1:%d" % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, form=None, origin=True, lang="en"):
        connection = http.client.HTTPConnection(self.host, timeout=10)
        headers = {"Accept-Language": lang}
        body = None
        if form is not None:
            body = urlencode(form, doseq=True)
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            if origin:
                headers["Origin"] = origin if isinstance(origin, str) else "http://" + self.host
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        text = response.read().decode("utf-8")
        connection.close()
        return response.status, response.getheader("Location"), text

    def get(self, path, **more):
        return self.request("GET", path, **more)

    def post(self, path, form, **more):
        return self.request("POST", path, form, **more)

    def connect(self):
        form = {"url": "https://nas.example", "username": "updater", "api_key": SECRET}
        self.post("/connection", {**form, "action": "test"})
        status, location, _ = self.post("/connection", {**form, "api_key": "",
                                                        "action": "save"})
        self.assertEqual((status, location), (303, "/connection?saved=1#saved"))
        text = self.get("/connection?saved=1")[2]
        self.assertIn('id="saved"', text)                   # beside the buttons
        self.assertLess(text.index('value="save"'), text.index('id="saved"'))
        self.assertNotIn('id="saved"', self.get("/connection")[2])
        self.wait_idle()

    def wait_idle(self):
        for _ in range(200):
            view = self.runner.view()
            if not view.busy and view.apps is not None:
                return
            time.sleep(0.02)
        self.fail("the runner stayed busy")

    # --- tests -------------------------------------------------------------------

    def test_every_page_opens_in_both_languages(self):
        for configured in (False, True):
            if configured:
                self.connect()
            for lang in i18n.LANGS:
                for _, path in web.NAV:
                    status, _, text = self.get(path, lang=lang)
                    self.assertEqual(status, 200, path)
                    self.assertIn('<html lang="%s">' % lang, text)
        self.assertEqual(self.get("/nothing")[0], 404)

    def test_before_the_connection(self):
        _, _, text = self.get("/")
        self.assertIn("has not been set up yet", text)
        self.assertIn("disabled", text)                     # nothing to check yet
        self.assertIn("appear here once the connection", self.get("/apps")[2])

    def test_forms_from_elsewhere_are_refused(self):
        self.connect()
        form = {"app": "bazarr"}
        self.assertEqual(self.post("/update", form, origin=False)[0], 403)
        self.assertEqual(self.post("/update", form, origin="http://evil.example")[0], 403)
        self.assertEqual(self.post("/safety", {"start_timeout": "600"}, origin=False)[0], 403)
        self.assertEqual(self.history.runs(), [])
        self.assertEqual(self.nas.apps["bazarr"]["app_version"], "1.6.2")

    def test_save_needs_a_passed_test_of_the_same_values(self):
        form = {"url": "https://nas.example", "username": "updater", "api_key": SECRET}
        status, _, text = self.post("/connection", {**form, "action": "save"})
        self.assertEqual(status, 200)
        self.assertIn("changed after the test", text)
        self.assertIsNone(self.store.get()["connection"])
        self.post("/connection", {**form, "action": "test"})
        self.assertIn("TrueNAS lists 10 apps", self.get("/connection")[2])
        self.post("/connection", {**form, "username": "other", "action": "save"})
        self.assertIsNone(self.store.get()["connection"])
        self.post("/connection", {**form, "action": "save"})
        self.assertEqual(self.store.get()["connection"]["api_key"], SECRET)

    def test_plain_http_is_refused(self):
        form = {"url": "http://nas.example", "username": "u", "api_key": "k", "action": "test"}
        self.assertIn("starts with https://", self.post("/connection", form)[2])
        self.assertIsNone(self.app.tested)

    def test_the_api_key_is_never_sent_back(self):
        self.connect()
        self.post("/connection", {"url": "https://nas.example", "username": "updater",
                                  "api_key": SECRET, "action": "test"})
        for _, path in web.NAV:
            self.assertNotIn(SECRET, self.get(path)[2], path)

    def test_update_now(self):
        self.connect()
        self.assertIn("Waiting for you", self.get("/")[2])
        status, location, _ = self.post("/update", {"app": "nextcloud"})
        self.assertEqual((status, location), (303, "/"))
        for _ in range(200):
            if self.nas.apps["nextcloud"]["app_version"] == "32.0.1":
                break
            time.sleep(0.02)
        self.assertNotIn("No app had an update", self.get("/history")[2])   # still running
        self.wait_idle()
        self.assertEqual(self.nas.apps["nextcloud"]["app_version"], "32.0.1")
        text = self.get("/history")[2]
        self.assertIn("nextcloud", text)
        self.assertIn("UPDATED", text)

    def test_settings_are_saved_and_checked(self):
        self.connect()
        form = {"policy-" + name: "auto" for name in self.nas.apps}
        self.assertIn("Choose one of the options",
                      self.post("/apps", {"default_policy": "auto", "policy-emby": "x"})[2])
        self.post("/apps", {**form, "default_policy": "notify", "policy-emby": "ignore"})
        settings = self.store.get()["apps"]
        self.assertEqual((settings["default_policy"], settings["only_running"]),
                         ("notify", False))
        self.assertEqual(settings["policies"]["emby"], "ignore")
        self.assertEqual(settings["policies"]["bazarr"], "auto")
        self.assertEqual(len(settings["policies"]), len(self.nas.apps))
        self.assertIn("Ignored.", self.get("/")[2])

        times = {"days": "0", "start": "03:00", "end": "06:00", "timezone": "UTC"}
        self.post("/schedule", times)                       # saved, but switched off
        self.assertIn("The schedule is off", self.get("/schedule?saved=1")[2])
        self.assertNotIn("The schedule is off", self.get("/schedule")[2])
        self.post("/schedule", {**times, "enabled": "on"})
        self.assertNotIn("The schedule is off", self.get("/schedule?saved=1")[2])

        bad = {"enabled": "on", "start": "3", "end": "06:00", "timezone": "Mars/Base"}
        text = self.post("/schedule", bad)[2]
        for message in ("Type a time", "at least one day", "from the list"):
            self.assertIn(message, text)
        self.post("/schedule", {"enabled": "on", "days": ["0", "3"], "start": "03:00",
                                "end": "06:00", "timezone": "America/Sao_Paulo"})
        config = self.store.get()
        self.assertEqual(config["schedule"], {"enabled": True, "days": [0, 3],
                                              "start": "03:00", "end": "06:00"})
        self.assertIn("Next run:", self.get("/")[2])

        self.assertIn("from 60 to 3600", self.post("/safety", {"start_timeout": "5"})[2])
        self.post("/safety", {"auto_rollback": "on", "start_timeout": "900"})
        self.assertEqual(self.store.get()["safety"], {
            "snapshot_hostpaths": False, "auto_rollback": True, "start_timeout": 900})

    def test_language_link(self):
        status, location, _ = self.get("/lang?l=pt-BR&next=/apps")
        self.assertEqual((status, location), (303, "/apps"))
        self.assertEqual(self.get("/lang?l=pt-BR&next=//evil.example")[1], "/")


class ReadmeTest(unittest.TestCase):
    def test_the_yaml_in_the_readme_is_the_compose_file(self):
        root = SOURCES.parent
        compose = (root / "compose.yaml").read_text(encoding="utf-8")
        self.assertIn("```yaml\n" + compose + "```",
                      (root / "README.md").read_text(encoding="utf-8"))


class TextsTest(unittest.TestCase):
    def test_both_languages_have_the_same_texts(self):
        self.assertEqual(set(i18n._TEXTS["en"]), set(i18n._TEXTS["pt-BR"]))

    def test_every_text_used_exists(self):
        source = (SOURCES / "web.py").read_text(encoding="utf-8")
        used = set(re.findall(r'"((?:nav|btn|status|col|kind|fate|policy|connection|field|help|'
                              r'err|apps|schedule|safety|history|trigger|outcome|reason|day|'
                              r'error|demo|lang)\.[a-z0-9_.]+)"', source))
        known = set(i18n._TEXTS["en"])
        missing = {key for key in used if not key.endswith(".") and key not in known}
        self.assertEqual(missing, set())
        for prefix, names in (("fate.", ("auto", "notify", "major", "ignored", "stopped")),
                              ("outcome.", (runner.UPDATED, runner.REDEPLOYED, runner.PENDING,
                                            runner.SKIPPED, runner.FAILED, runner.ROLLED_BACK,
                                            runner.RESTARTING)),
                              ("reason.", ("ignored", "stopped", "window", "major", "notify",
                                           "error", "not_running", "no_rollback",
                                           "rollback_failed")),
                              ("trigger.", ("schedule", "manual"))):
            for name in names:
                self.assertIn(prefix + name, known)


if __name__ == "__main__":
    unittest.main()
