"""What kind of update an app has, and what its policy says to do with it."""

import re
from dataclasses import dataclass

# Policies, chosen per app on the Apps page.
ALWAYS = "always"       # update by itself, new major versions included
AUTO = "auto"           # update by itself, except to a new major version
NOTIFY = "notify"       # never update by itself; show the update and wait for a click
IGNORE = "ignore"       # leave the app alone
POLICIES = (ALWAYS, AUTO, NOTIFY, IGNORE)

# Kinds of update, from the smallest to the largest.
IMAGE = "image"         # same versions, a newer image for the same tag
CATALOG = "catalog"     # the catalog item changed, the application version did not
MINOR = "minor"         # the application version changed inside the same major version
MAJOR = "major"         # the application's major version changed, or cannot be compared
KINDS = (IMAGE, CATALOG, MINOR, MAJOR)

# Decisions.
APPLY = "apply"
PENDING = "pending"     # waits for the "Update now" button
SKIP = "skip"

_NUMBER = re.compile(r"\d+")


@dataclass
class Update:
    """An available update of one app."""
    kind: str
    from_version: str           # catalog item
    to_version: str
    from_app_version: str       # application
    to_app_version: str
    changelog: str = ""


def app_version_of(human_version: str, version: str) -> str:
    """The application part of a human version such as "1.6.2_1.3.22"."""
    suffix = "_" + version
    if version and human_version.endswith(suffix):
        return human_version[:-len(suffix)]
    return human_version.rsplit("_", 1)[0] if "_" in human_version else human_version


def major_of(version: str):
    """The first number of a version: 2 for "v2.14.1", None for "latest"."""
    found = _NUMBER.search(version)
    return int(found.group()) if found else None


def classify(app, summary: dict) -> Update:
    """summary is the answer of app.upgrade_summary for this app."""
    to_version = str(summary.get("upgrade_version") or "")
    to_app = app_version_of(str(summary.get("upgrade_human_version") or ""), to_version)
    if to_version == app.version:
        kind = IMAGE
        to_app = app.app_version
    elif to_app == app.app_version:
        kind = CATALOG
    else:
        before, after = major_of(app.app_version), major_of(to_app)
        # A version that cannot be read is treated as the careful case.
        kind = MINOR if before is not None and before == after else MAJOR
    changelog = str(summary.get("changelog") or "").strip()
    return Update(kind, app.version, to_version, app.app_version, to_app,
                  "" if kind == IMAGE else changelog)


def decide(policy: str, kind: str) -> str:
    """What a scheduled run does with an update of this kind."""
    if policy == IGNORE:
        return SKIP
    if policy == ALWAYS or (policy == AUTO and kind != MAJOR):
        return APPLY
    return PENDING


def policy_of(settings: dict, name: str) -> str:
    """settings is the "apps" part of the configuration."""
    return settings["policies"].get(name, settings["default_policy"])
