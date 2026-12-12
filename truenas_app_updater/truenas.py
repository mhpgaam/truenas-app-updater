"""The TrueNAS middleware API: connect, sign in, call. Nothing else imports the client.

Every change goes through the same calls as the buttons of the TrueNAS Apps page. Docker is
never touched.
"""

import contextlib
from dataclasses import dataclass, field
from urllib.parse import urlsplit

CONNECT_TIMEOUT = 20        # seconds for an ordinary call; jobs wait as long as they take


class Error(Exception):
    """A call that failed, with the middleware's own message."""


class AuthError(Error):
    """The NAS answered, and refused the user name or the API key."""


def websocket_uri(url: str) -> str:
    """wss://host/api/current for an https:// address.

    Plain http is refused: TrueNAS revokes an API key that was sent without TLS.
    """
    parts = urlsplit(url.strip())
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("the address must start with https://")
    return "wss://{}/api/current".format(parts.netloc)


@dataclass
class App:
    """One entry of app.query, reduced to what the updater uses."""
    name: str
    state: str                      # RUNNING, STOPPED, DEPLOYING, CRASHED...
    version: str                    # version of the catalog item
    app_version: str                # version of the application inside it
    upgrade_available: bool
    image_update: bool              # a newer image exists for a tag the app already uses
    custom: bool
    container_ids: list = field(default_factory=list)
    images: list = field(default_factory=list)

    @property
    def running(self) -> bool:
        return self.state == "RUNNING"

    @property
    def has_update(self) -> bool:
        return self.upgrade_available or self.image_update


def parse_app(entry: dict) -> App:
    workloads = entry.get("active_workloads") or {}
    containers = workloads.get("container_details") or []
    metadata = entry.get("metadata") or {}
    return App(
        name=entry.get("name") or entry.get("id") or "",
        state=str(entry.get("state") or "UNKNOWN").upper(),
        version=str(entry.get("version") or ""),
        app_version=str(metadata.get("app_version") or ""),
        upgrade_available=bool(entry.get("upgrade_available")),
        image_update=bool(entry.get("image_updates_available")),
        custom=bool(entry.get("custom_app")),
        container_ids=[c.get("id") or "" for c in containers],
        images=[c.get("image") or "" for c in containers],
    )


class Session:
    """One signed-in connection."""

    def __init__(self, client, errors) -> None:
        self._client = client
        self._errors = errors

    def call(self, method: str, *args, job: bool = False):
        try:
            if job:
                return self._client.call(method, *args, job=True)
            return self._client.call(method, *args, timeout=CONNECT_TIMEOUT)
        except self._errors as error:
            raise Error(message_of(error)) from error

    def apps(self) -> list:
        return sorted((parse_app(entry) for entry in self.call("app.query")),
                      key=lambda app: app.name)

    def app(self, name: str):
        entries = self.call("app.query", [["name", "=", name]])
        return parse_app(entries[0]) if entries else None


def message_of(error: Exception) -> str:
    text = getattr(error, "error", None) or str(error) or type(error).__name__
    return " ".join(str(text).split())


class TrueNAS:
    """Opens sessions with the settings of the Connection page."""

    def __init__(self, connection: dict) -> None:
        self.connection = connection

    @contextlib.contextmanager
    def session(self):
        # Imported here so that everything else, the tests included, works without it.
        from truenas_api_client import Client
        from truenas_api_client.exc import ClientException

        errors = (ClientException, OSError)
        connection = self.connection
        uri = websocket_uri(connection["url"])
        try:
            client = Client(uri=uri, verify_ssl=bool(connection.get("verify_tls")),
                            call_timeout=CONNECT_TIMEOUT)
        except Exception as error:      # refused, unreachable, bad certificate
            raise Error(message_of(error)) from error
        try:
            try:
                answer = client.call("auth.login_ex", {
                    "mechanism": "API_KEY_PLAIN",
                    "username": connection["username"],
                    "api_key": connection["api_key"],
                })
            except errors as error:
                raise Error(message_of(error)) from error
            if not answer or answer.get("response_type") != "SUCCESS":
                raise AuthError((answer or {}).get("response_type") or "AUTH_ERR")
            yield Session(client, errors)
        finally:
            with contextlib.suppress(Exception):
                client.close()
