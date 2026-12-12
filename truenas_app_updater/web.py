"""HTTP server and page rendering. Server-rendered HTML, no JavaScript.

The pages have no sign-in: whoever reaches the port may change everything. The API key is
never sent back to the browser, and a form is accepted only when it was sent by one of
these pages.
"""

import html
import sys
import threading
import zoneinfo
from datetime import datetime
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from string import Template
from urllib.parse import parse_qs, quote, urlsplit

from . import STAGE, __version__, i18n, policy, runner as rn
from . import store as st
from . import truenas

ROOT = Path(__file__).parent
REFRESH_SECONDS = 60
BUSY_SECONDS = 3            # reload this often while something is running
MAX_BODY = 64 * 1024
SHOWN_RUNS = 50
NAV = (
    ("status", "/"),
    ("connection", "/connection"),
    ("apps", "/apps"),
    ("schedule", "/schedule"),
    ("safety", "/safety"),
    ("history", "/history"),
)
SETTINGS = ("connection", "apps", "schedule", "safety")
STATIC = {"style.css": "text/css; charset=utf-8"}
CSP = ("default-src 'none'; style-src 'self'; img-src 'self' data:; "
       "form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
MASK = "•" * 8         # stands in the key box for a stored API key
TICK = "✓︎"       # text-style check mark and cross, never the emoji glyphs
CROSS = "✗︎"
ARROW = "→"
STATE_BADGES = {"RUNNING": "running", "STOPPED": "stopped", "CRASHED": "crashed"}


class App:
    def __init__(self, store, history, runner, connect=truenas.TrueNAS,
                 demo: bool = False) -> None:
        self.store = store
        self.history = history
        self.runner = runner
        self.connect = connect
        self.demo = demo
        self.tested = None      # the last connection test: {"values", "ok", "text", "count"}


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address) -> None:
        """A browser that went away is not news; anything else gets one line, not a traceback."""
        error = sys.exc_info()[1]
        if not isinstance(error, (ConnectionError, TimeoutError)):
            print("truenas-app-updater: request failed: %r" % error, flush=True)


def make_server(host: str, port: int, app: App) -> Server:
    handler = type("BoundHandler", (Handler,), {"app": app})
    return Server((host, port), handler)


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def render(name: str, **context) -> str:
    """Fill a template. Every value must already be HTML-safe."""
    text = (ROOT / "templates" / name).read_text(encoding="utf-8")
    return Template(text).substitute(context)


class Handler(BaseHTTPRequestHandler):
    app: App
    server_version = "truenas-app-updater"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 30

    def log_message(self, format, *args) -> None:
        """Requests are not logged: the log holds only what was done to the apps."""

    # --- request handling --------------------------------------------------------

    def do_GET(self) -> None:
        self.handle_request("GET")

    def do_POST(self) -> None:
        self.handle_request("POST")

    def handle_request(self, method: str) -> None:
        url = urlsplit(self.path)
        self.route = url.path
        self.query = parse_qs(url.query)
        self.form = {}
        self.out_headers = []
        self.lang = i18n.pick(self._cookie("lang"), self.headers.get("Accept-Language"))
        self.cfg = self.app.store.get()

        if method == "GET" and self.route.startswith("/static/"):
            self.send_static(self.route[len("/static/"):])
            return
        if method == "POST" and not self._read_form():
            return
        handler = self._routes().get((method, self.route))
        if handler is None:
            self.page_error(404)
        else:
            handler()

    def _routes(self) -> dict:
        routes = {
            ("GET", "/"): self.page_status,
            ("POST", "/check"): self.post_check,
            ("POST", "/update"): self.post_update,
            ("GET", "/history"): self.page_history,
            ("GET", "/lang"): self.set_lang,
        }
        for key in SETTINGS:
            routes[("GET", "/" + key)] = lambda key=key: self.page_settings(key)
            routes[("POST", "/" + key)] = lambda key=key: getattr(self, "_save_" + key)()
        return routes

    def _own_page(self) -> bool:
        """True when the form was sent by a page of this server.

        There is no sign-in, so this is what stops another site, open in the same browser,
        from pressing the buttons. Browsers always say where a form comes from.
        """
        source = self.headers.get("Origin") or self.headers.get("Referer") or ""
        host = self.headers.get("Host", "")
        return bool(host) and urlsplit(source).netloc == host

    def _read_form(self) -> bool:
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            length = -1
        kind = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if not 0 <= length <= MAX_BODY or kind != "application/x-www-form-urlencoded":
            self.close_connection = True
            self.page_error(400)
            return False
        body = self.rfile.read(length).decode("utf-8", "replace")
        if not self._own_page():
            self.page_error(403)
            return False
        self.form = parse_qs(body, keep_blank_values=True)
        return True

    # --- small helpers -----------------------------------------------------------

    def tr(self, key: str, **values) -> str:
        return i18n.t(self.lang, key, **values)

    def zone(self) -> zoneinfo.ZoneInfo:
        return zoneinfo.ZoneInfo(self.cfg["timezone"])

    def _cookie(self, name: str) -> str | None:
        try:
            jar = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        return jar[name].value if name in jar else None

    def _param(self, name: str) -> str:
        return self.query.get(name, [""])[0]

    def field(self, name: str) -> str:
        return self.form.get(name, [""])[0].strip()

    def fields(self) -> dict:
        """The form with one value per name, except "days", which keeps all of them."""
        flat = {name: values[0] for name, values in self.form.items()}
        flat["days"] = self.form.get("days", [])
        return flat

    def when(self, moment, now=None) -> str:
        """A moment in the chosen time zone: the time alone when it is today."""
        if isinstance(moment, str):
            moment = datetime.fromisoformat(moment)
        moment = moment.astimezone(self.zone())
        now = now or datetime.now(self.zone())
        if moment.date() == now.date():
            return moment.strftime("%H:%M:%S")
        return moment.strftime("%Y-%m-%d %H:%M")

    # --- responses ---------------------------------------------------------------

    def send_body(self, status: int, content_type: str, body: bytes, headers=()) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        for name, value in (*self.out_headers, *headers):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def redirect(self, location: str) -> None:
        self.send_body(303, "text/plain; charset=utf-8", b"", headers=(("Location", location),))

    def send_static(self, name: str) -> None:
        if name not in STATIC:
            self.page_error(404)
            return
        self.send_body(200, STATIC[name], (ROOT / "static" / name).read_bytes())

    def send_page(self, page: str, heading: str, content: str, *, status: int = 200,
                  refresh: int = 0) -> None:
        nav = '<nav aria-label="{}">{}</nav>'.format(esc(self.tr("nav.label")), "".join(
            '<a href="{href}"{current}>{label}</a>'.format(
                href=href,
                current=' aria-current="page"' if key == page else "",
                label=esc(self.tr("nav." + key)))
            for key, href in NAV))
        langs = "".join(
            '<strong>{name}</strong>'.format(name=esc(i18n.LANG_NAMES[code]))
            if code == self.lang else
            '<a href="/lang?l={code}&amp;next={next}">{name}</a>'.format(
                code=quote(code), next=quote(self.route, safe="/"),
                name=esc(i18n.LANG_NAMES[code]))
            for code in i18n.LANGS)
        banner = ""
        if self.app.demo:
            banner = '<p class="demo">{}</p>'.format(esc(self.tr("demo.banner")))
        meta = ""
        if refresh:
            meta = '<meta http-equiv="refresh" content="{}">'.format(refresh)
        body = render(
            "base.html",
            lang=esc(self.lang),
            title=esc(heading) + " · truenas-app-updater",
            refresh=meta,
            nav=nav,
            demo=banner,
            heading=esc(heading),
            content=content,
            lang_label=esc(self.tr("lang.label")),
            langs=langs,
            version=esc(" ".join(filter(None, (__version__, STAGE)))),
            stage='<span class="tag stage">{}</span>'.format(esc(STAGE)) if STAGE else "",
        )
        self.send_body(status, "text/html; charset=utf-8", body.encode("utf-8"))

    def page_error(self, status: int) -> None:
        content = '<p class="note">{text}</p><p><a href="/">{back}</a></p>'.format(
            text=esc(self.tr("error.%d.text" % status)), back=esc(self.tr("error.back")))
        self.send_page("", self.tr("error.%d" % status), content, status=status)

    def set_lang(self) -> None:
        code = self._param("l")
        target = self._param("next")
        if not target.startswith("/") or target.startswith("//"):
            target = "/"
        if code in i18n.LANGS:
            self.out_headers.append(
                ("Set-Cookie", "lang={}; Path=/; Max-Age=31536000; SameSite=Lax".format(code)))
        self.redirect(target)

    # --- form building -----------------------------------------------------------

    def form_open(self, action: str, cls: str = "form") -> str:
        return '<form class="{}" method="post" action="{}">'.format(cls, action)

    def _wrap(self, name: str, label_key: str, control: str, help_key: str, error: str) -> str:
        parts = ['<div class="field{}">'.format(" invalid" if error else ""),
                 '<label for="f-{}">{}</label>'.format(name, esc(self.tr(label_key))),
                 control]
        if help_key:
            parts.append('<p class="help">{}</p>'.format(esc(self.tr(help_key))))
        if error:
            parts.append('<p class="error">{}</p>'.format(esc(self.tr(error))))
        parts.append("</div>")
        return "".join(parts)

    def text_field(self, name: str, label_key: str, value="", *, kind: str = "text",
                   help_key: str = "", error: str = "", attrs: str = "") -> str:
        control = '<input id="f-{0}" name="{0}" type="{1}" value="{2}"{3}>'.format(
            name, kind, esc(value), " " + attrs if attrs else "")
        return self._wrap(name, label_key, control, help_key, error)

    def select(self, name: str, options, selected: str) -> str:
        return '<select id="f-{0}" name="{0}">{1}</select>'.format(esc(name), "".join(
            '<option value="{}"{}>{}</option>'.format(
                esc(value), " selected" if value == selected else "", esc(text))
            for value, text in options))

    def select_field(self, name: str, label_key: str, options, selected: str, *,
                     help_key: str = "", error: str = "") -> str:
        return self._wrap(name, label_key, self.select(name, options, selected), help_key,
                          error)

    def check_field(self, name: str, label_key: str, checked: bool, *, help_key: str = "",
                    value: str = "on") -> str:
        box = ('<label class="check"><input type="checkbox" name="{}" value="{}"{}>'
               '<span>{}</span></label>').format(
                   name, value, " checked" if checked else "", esc(self.tr(label_key)))
        if help_key:
            box += '<p class="help">{}</p>'.format(esc(self.tr(help_key)))
        return '<div class="field">{}</div>'.format(box)

    def button(self, label_key: str, action: str = "", cls: str = "primary",
               disabled: bool = False) -> str:
        value = ' name="action" value="{}"'.format(action) if action else ""
        return '<button class="btn {}"{}{}>{}</button>'.format(
            cls, value, " disabled" if disabled else "", esc(self.tr(label_key)))

    def notice(self, kind: str, text: str) -> str:
        return '<p class="notice notice-{}" role="status">{}</p>'.format(kind, esc(text))

    def badge(self, kind: str, text: str) -> str:
        return '<span class="badge badge-{}">{}</span>'.format(esc(kind), esc(text))

    def _intro(self, key: str) -> str:
        return '<p class="intro">{}</p>'.format(esc(self.tr(key)))

    def versions(self, app_version: str, version: str) -> str:
        """An application version with the catalog version beside it."""
        main = app_version or version or "–"
        extra = ""
        if app_version and version and version != app_version:
            extra = ' <span class="muted">({})</span>'.format(esc(version))
        return '<span class="version">{}{}</span>'.format(esc(main), extra)

    # --- status ------------------------------------------------------------------

    def _problem(self, view) -> str:
        """The notice for a NAS that is not configured or does not answer."""
        if not self.cfg["connection"]:
            return '<p class="notice notice-info">{} <a href="/connection">{}</a></p>'.format(
                esc(self.tr("status.no_connection")), esc(self.tr("status.go_connection")))
        if view.auth_error:
            return self.notice("error", self.tr("status.auth_error"))
        if view.error:
            return self.notice("error", self.tr("status.error", error=view.error))
        return ""

    def _next_run(self, now) -> str:
        settings = self.cfg["schedule"]
        planned = rn.Scheduler.plan(self.cfg, now)
        if planned is None:
            return self.tr("status.schedule_off")
        day = self.tr("day.%d" % planned.weekday())
        return self.tr("status.next_run", day=day, time=planned.strftime("%H:%M"),
                       end=settings["end"])

    def _fate(self, app, update) -> str:
        """What the next scheduled run does with this update."""
        settings = self.cfg["apps"]
        decision = policy.decide(policy.policy_of(settings, app.name), update.kind)
        if decision == policy.SKIP:
            return "ignored"
        if settings["only_running"] and not app.running:
            return "stopped"
        if decision == policy.PENDING:
            return "major" if update.kind == policy.MAJOR else "notify"
        return "auto"

    def page_status(self) -> None:
        view = self.app.runner.view()
        now = datetime.now(self.zone())
        busy = bool(view.busy)
        out = [self._problem(view)]
        if self._param("busy"):
            out.append(self.notice("error", self.tr("status.was_busy")))
        if view.busy == "check":
            out.append('<p class="notice notice-info busy">{}</p>'.format(
                esc(self.tr("status.checking"))))
        elif busy:
            text = self.tr("status.updating", app=view.current) if view.current \
                else self.tr("status.preparing")
            out.append('<p class="notice notice-info busy">{}</p>'.format(esc(text)))

        apps = view.apps or []
        if view.apps is not None:
            waiting = [a for a in apps if a.name in view.updates
                       and self._fate(a, view.updates[a.name]) in ("major", "notify")]
            if not view.updates:
                summary, mood = self.tr("status.all_current", count=len(apps)), "up"
            elif waiting:
                summary, mood = self.tr("status.waiting", count=len(view.updates),
                                        waiting=len(waiting)), "suspect"
            else:
                summary, mood = self.tr("status.updates", count=len(view.updates)), "suspect"
            out.append('<p class="summary summary-{}" role="status">{}</p>'.format(
                mood, esc(summary)))

        checked = self.tr("status.checked", time=self.when(view.checked_at, now)) \
            if view.checked_at else self.tr("status.never_checked")
        out.append('<div class="toolbar">{}{}</form><p class="meta">{} · {}</p></div>'.format(
            self.form_open("/check", "inline"),
            self.button("btn.check", cls="secondary",
                        disabled=busy or not self.cfg["connection"]),
            esc(checked), esc(self._next_run(now))))

        if apps:
            # Apps with an update first, then the others, each group by name.
            ordered = sorted(apps, key=lambda a: (a.name not in view.updates, a.name))
            rows = "".join(self._status_row(app, view, busy) for app in ordered)
            out.append(
                '<table class="list apps"><thead><tr><th>{}</th><th>{}</th><th>{}</th>'
                '<th>{}</th><th></th></tr></thead><tbody>{}</tbody></table>'.format(
                    esc(self.tr("col.app")), esc(self.tr("col.state")),
                    esc(self.tr("col.installed")), esc(self.tr("col.update")), rows))
        self.send_page("status", self.tr("nav.status"), "".join(out),
                       refresh=BUSY_SECONDS if busy else REFRESH_SECONDS)

    def _status_row(self, app, view, busy: bool) -> str:
        update = view.updates.get(app.name)
        name = esc(app.name)
        if app.name == view.self_name:
            name += ' <span class="tag">{}</span>'.format(esc(self.tr("status.self")))
        state = self.badge(STATE_BADGES.get(app.state, "busy"), app.state)
        installed = self.versions(app.app_version, app.version)
        if update is None:
            return ('<tr><td>{}</td><td>{}</td><td>{}</td><td class="muted">{}</td>'
                    '<td></td></tr>').format(name, state, installed,
                                             esc(self.tr("status.current")))
        if update.kind == policy.IMAGE:
            target = esc(self.tr("kind.image"))
        else:
            target = '<span class="arrow">{}</span> {} {}'.format(
                ARROW, self.versions(update.to_app_version, update.to_version),
                self.badge("pending" if update.kind == policy.MAJOR else "none",
                           self.tr("kind." + update.kind)))
        fate = self._fate(app, update)
        target += '<span class="what">{}</span>'.format(esc(self.tr("fate." + fate)))
        if update.changelog:
            target += ('<details class="changelog"><summary>{}</summary><pre>{}</pre>'
                       '</details>').format(esc(self.tr("status.changelog")),
                                            esc(update.changelog))
        action = ('{}<input type="hidden" name="app" value="{}">{}</form>').format(
            self.form_open("/update", "inline"), esc(app.name),
            self.button("btn.update", cls="small " + ("primary" if fate != "auto"
                                                       else "secondary"), disabled=busy))
        return '<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>'.format(
            name, state, installed, target, action)

    def post_check(self) -> None:
        threading.Thread(target=self.app.runner.check, daemon=True).start()
        self.redirect("/")

    def post_update(self) -> None:
        """The "Update now" button: this one app, now, whatever its policy and the window."""
        name = self.field("app")
        view = self.app.runner.view()
        if name not in view.updates:
            self.redirect("/")
            return
        if view.busy:
            self.redirect("/?busy=1")
            return
        threading.Thread(target=self.app.runner.run, args=("manual",), kwargs={"only": name},
                         daemon=True).start()
        self.redirect("/")

    # --- settings pages ------------------------------------------------------------

    def page_settings(self, key: str, errors: dict | None = None,
                      values: dict | None = None) -> None:
        errors = errors or {}
        out = self.notice("error", self.tr(errors["_"])) if "_" in errors else ""
        out += getattr(self, "_form_" + key)(errors, values)
        self.send_page(key, self.tr("nav." + key), out)

    def _saved(self, key: str) -> None:
        """Back to the form, at its buttons, where the confirmation is shown."""
        self.redirect("/{}?saved=1#saved".format(key))

    def actions(self, *buttons: str, warning: str = "") -> str:
        """The buttons of a form and, right after saving, the confirmation beside them.

        `warning` is the key of a text added to the confirmation when what was saved
        leaves the tool doing nothing.
        """
        saved = ""
        if self._param("saved"):
            saved = '<span id="saved" class="saved" role="status">{} {}</span>'.format(
                TICK, esc(self.tr("saved")))
            if warning:
                saved += ' <span class="saved-warning">{}</span>'.format(
                    esc(self.tr(warning)))
        return '<p class="actions">{}{}</p></form>'.format(" ".join(buttons), saved)

    # --- connection ------------------------------------------------------------------

    def _form_connection(self, errors, values) -> str:
        saved = self.cfg["connection"]
        tested = self.app.tested
        if values is None:
            values = (tested["values"] if tested else saved) or {
                "url": "https://", "username": "", "api_key": "", "verify_tls": False}
        # Save is unlocked by a passed test of exactly these values.
        result = tested if tested and tested["values"] == values else None
        ready = not errors and bool(result and result["ok"])
        has_key = bool(values.get("api_key"))
        out = (self._intro("connection.intro")
               + self.form_open("/connection")
               + self.text_field("url", "field.url", values["url"], help_key="help.url",
                                 error=errors.get("url", ""),
                                 attrs='autocomplete="off" inputmode="url"')
               + self.text_field("username", "field.username", values["username"],
                                 help_key="help.username", error=errors.get("username", ""),
                                 attrs='autocomplete="off"')
               + self.text_field("api_key", "field.api_key", "", kind="password",
                                 help_key="help.api_key.kept" if has_key else "help.api_key",
                                 error=errors.get("api_key", ""),
                                 attrs='autocomplete="off" placeholder="{}"'.format(
                                     MASK if has_key else ""))
               + self.check_field("verify_tls", "field.verify_tls", values["verify_tls"],
                                  help_key="help.verify_tls")
               + self.actions(
                   self.button("btn.test", "test", "secondary" if ready else "primary"),
                   self.button("btn.save", "save", "primary" if ready else "secondary",
                               disabled=not ready)))
        if result:
            mark, cls = (TICK, "ok") if result["ok"] else (CROSS, "fail")
            text = self.tr("connection.ok", count=result["count"]) if result["ok"] \
                else self.tr("connection.fail." + result["why"], error=result["text"])
            out += ('<h3>{}</h3><ul class="checks"><li class="{}"><span class="mark" '
                    'aria-hidden="true">{}</span> {}</li></ul>').format(
                        esc(self.tr("connection.result")), cls, mark, esc(text))
        elif not errors:
            out += '<p class="help">{}</p>'.format(esc(self.tr("connection.need_test")))
        return out

    def _try(self, connection: dict) -> dict:
        """Sign in and list the apps: what every run needs to be able to do."""
        result = {"values": connection, "ok": False, "why": "error", "text": "", "count": 0}
        try:
            with self.app.connect(connection).session() as session:
                result["count"] = len(session.apps())
                result["ok"] = True
        except truenas.AuthError:
            result["why"] = "auth"
        except truenas.Error as error:
            result["text"] = str(error)
        return result

    def _save_connection(self) -> None:
        """"Test" checks the typed values and saves nothing; only Save saves."""
        app = self.app
        tested = app.tested
        # An empty key box means the key that is already known: the tested one, else the
        # saved one.
        known = tested["values"] if tested else self.cfg["connection"]
        connection, errors = st.check_connection(self.fields(), known)
        if errors:
            values = {"url": self.field("url"), "username": self.field("username"),
                      "api_key": self.field("api_key") or (known or {}).get("api_key", ""),
                      "verify_tls": self.field("verify_tls") == "on"}
            self.page_settings("connection", errors, values)
            return
        if self.field("action") == "test":
            app.tested = self._try(connection)
            self.redirect("/connection")
            return
        if not (tested and tested["ok"] and tested["values"] == connection):
            # Something was changed after the test: the result no longer counts.
            self.page_settings("connection", {"_": "err.retest"}, connection)
            return
        app.store.update(lambda config: config.__setitem__("connection", connection))
        app.tested = None
        app.runner.forget()
        threading.Thread(target=app.runner.check, daemon=True).start()
        self._saved("connection")

    # --- apps ----------------------------------------------------------------------

    def _policy_options(self):
        return [(code, self.tr("policy." + code)) for code in policy.POLICIES]

    def _form_apps(self, errors, values) -> str:
        settings = self.cfg["apps"]
        view = self.app.runner.view()
        default = settings["default_policy"]
        out = self._intro("apps.intro") + self.form_open("/apps", "form wide")
        general = (self.select_field("default_policy", "field.default_policy",
                                     self._policy_options(), default,
                                     help_key="help.default_policy",
                                     error=errors.get("default_policy", ""))
                   + self.check_field("only_running", "field.only_running",
                                      settings["only_running"], help_key="help.only_running"))
        if view.apps:
            options = self._policy_options()
            rows = "".join(
                '<tr><td><label for="f-policy-{0}">{0}</label></td><td>{1}</td>'
                '<td>{2}</td></tr>'.format(
                    esc(app.name), self.badge(STATE_BADGES.get(app.state, "busy"), app.state),
                    self.select("policy-" + app.name, options,
                                settings["policies"].get(app.name, default)))
                for app in view.apps)
            out += ('<table class="list apps"><thead><tr><th>{}</th><th>{}</th>'
                    '<th>{}</th></tr></thead><tbody>{}</tbody></table>').format(
                        esc(self.tr("col.app")), esc(self.tr("col.state")),
                        esc(self.tr("col.policy")), rows)
        else:
            out += '<p class="note">{}</p>'.format(esc(self.tr("apps.none")))
        return out + general + self.actions(self.button("btn.save"))

    def _save_apps(self) -> None:
        view = self.app.runner.view()
        names = [app.name for app in view.apps or []]
        clean, errors = st.check_apps(self.fields(), names)
        if errors:
            self.page_settings("apps", errors)
            return

        def change(config):
            settings = config["apps"]
            settings["default_policy"] = clean["default_policy"]
            settings["only_running"] = clean["only_running"]
            settings["policies"].update(clean["chosen"])
        self.app.store.update(change)
        self._saved("apps")

    # --- schedule --------------------------------------------------------------------

    def _form_schedule(self, errors, values) -> str:
        settings = values or {**self.cfg["schedule"], "timezone": self.cfg["timezone"]}
        days = "".join(
            '<label class="check"><input type="checkbox" name="days" value="{0}"{1}>'
            '<span>{2}</span></label>'.format(
                day, " checked" if day in settings["days"] else "",
                esc(self.tr("day.%d" % day)))
            for day in range(7))
        day_error = ""
        if "days" in errors:
            day_error = '<p class="error">{}</p>'.format(esc(self.tr(errors["days"])))
        zones = [(name, name) for name in sorted(zoneinfo.available_timezones())]
        return (self._intro("schedule.intro")
                + self.form_open("/schedule")
                + self.check_field("enabled", "field.enabled", settings["enabled"])
                + '<fieldset class="field{}"><legend>{}</legend><div class="days">{}</div>'
                  '{}</fieldset>'.format(" invalid" if day_error else "",
                                         esc(self.tr("field.days")), days, day_error)
                + '<div class="row">'
                + self.text_field("start", "field.start", settings["start"], kind="time",
                                  help_key="help.start", error=errors.get("start", ""),
                                  attrs="required")
                + self.text_field("end", "field.end", settings["end"], kind="time",
                                  help_key="help.end", error=errors.get("end", ""),
                                  attrs="required")
                + "</div>"
                + self.select_field("timezone", "field.timezone", zones, settings["timezone"],
                                    help_key="help.timezone",
                                    error=errors.get("timezone", ""))
                + self.actions(self.button("btn.save"),
                               warning="" if settings["enabled"] else "schedule.off")
                + '<p class="note">{}</p>'.format(esc(self.tr("schedule.rules"))))

    def _save_schedule(self) -> None:
        form = self.fields()
        clean, zone, errors = st.check_schedule(form)
        if errors:
            values = {"enabled": form.get("enabled") == "on",
                      "days": [int(d) for d in form["days"] if d.isdigit()],
                      "start": form.get("start", ""), "end": form.get("end", ""),
                      "timezone": form.get("timezone", "")}
            self.page_settings("schedule", errors, values)
            return

        def change(config):
            config["schedule"] = clean
            config["timezone"] = zone
        self.app.store.update(change)
        self._saved("schedule")

    # --- safety ----------------------------------------------------------------------

    def _form_safety(self, errors, values) -> str:
        settings = values or self.cfg["safety"]
        return (self._intro("safety.intro")
                + self.form_open("/safety")
                + self.check_field("snapshot_hostpaths", "field.snapshot_hostpaths",
                                   settings["snapshot_hostpaths"],
                                   help_key="help.snapshot_hostpaths")
                + self.check_field("auto_rollback", "field.auto_rollback",
                                   settings["auto_rollback"], help_key="help.auto_rollback")
                + self.text_field("start_timeout", "field.start_timeout",
                                  settings["start_timeout"], kind="number",
                                  help_key="help.start_timeout",
                                  error=errors.get("start_timeout", ""),
                                  attrs='min="{}" max="{}" required'.format(
                                      st.MIN_TIMEOUT, st.MAX_TIMEOUT))
                + self.actions(self.button("btn.save")))

    def _save_safety(self) -> None:
        form = self.fields()
        clean, errors = st.check_safety(form)
        if errors:
            values = {"snapshot_hostpaths": form.get("snapshot_hostpaths") == "on",
                      "auto_rollback": form.get("auto_rollback") == "on",
                      "start_timeout": form.get("start_timeout", "")}
            self.page_settings("safety", errors, values)
            return
        self.app.store.update(lambda config: config.__setitem__("safety", clean))
        self._saved("safety")

    # --- history -------------------------------------------------------------------

    def page_history(self) -> None:
        runs = self.app.history.runs()[::-1][:SHOWN_RUNS]
        now = datetime.now(self.zone())
        busy = bool(self.app.runner.view().busy)
        if not runs:
            content = '<p class="note">{}</p>'.format(esc(self.tr("history.empty")))
        else:
            # Only the newest entry can be the run that is being made right now.
            content = "".join(self._run(run, now, live=busy and index == 0)
                              for index, run in enumerate(runs))
        self.send_page("history", self.tr("nav.history"), content,
                       refresh=BUSY_SECONDS if busy else 0)

    def _run(self, run: dict, now, live: bool = False) -> str:
        started = datetime.fromisoformat(run["started"])
        if run["ended"]:
            seconds = (datetime.fromisoformat(run["ended"]) - started).total_seconds()
            length = self.tr("history.took", duration=i18n.duration(seconds))
        else:
            length = self.tr("history.running" if live else "history.unfinished")
        when = started.astimezone(self.zone()).strftime("%Y-%m-%d %H:%M")
        items = "".join(self._item(item) for item in run["items"])
        if run["error"]:
            text = self.tr("history.not_configured") if run["error"] == "not_configured" \
                else self.tr("history.error", error=run["error"])
            body = '<p class="error">{}</p>'.format(esc(text))
        elif not items:
            # Until a run ends, an empty list does not mean there was nothing to do.
            body = '<p class="muted">{}</p>'.format(esc(self.tr("history.nothing"))) \
                if run["ended"] else ""
        else:
            body = "<ul>{}</ul>".format(items)
        return '<section class="run"><h2>{}</h2><p class="meta">{} · {}</p>{}</section>'.format(
            esc(when), esc(self.tr("trigger." + run["trigger"])), esc(length), body)

    def _item(self, item: dict) -> str:
        outcome = item["outcome"] or "restarting"
        if item["kind"] == policy.IMAGE:
            change = esc(self.tr("kind.image"))
        else:
            change = "{} {} {}".format(
                self.versions(item["from_app_version"], item["from_version"]), ARROW,
                self.versions(item["to_app_version"], item["to_version"]))
        text = ""
        if item["reason"]:
            text = self.tr("reason." + item["reason"], text=item["text"])
        return '<li>{} <strong>{}</strong> {}{}</li>'.format(
            self.badge(outcome, self.tr("outcome." + outcome)), esc(item["app"]), change,
            '<span class="text">{}</span>'.format(esc(text)) if text else "")
