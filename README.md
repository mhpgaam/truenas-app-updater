# truenas-app-updater

**Scheduled updates for the apps of a TrueNAS server.** A small self-hosted service that
applies app updates at the time you choose, the same way the **Update** button of the TrueNAS
Apps page does.

- Runs as one app on the TrueNAS it updates. Everything is configured in a web page; there is
  no configuration file and no environment variable.
- Talks only to the TrueNAS API. It never touches Docker: no Docker socket is mounted.
- You choose per app: update always, update except to a new major version, wait for you,
  or ignore.
- Updates one app at a time, inside a maintenance window, and updates itself last.
- No cloud service, no account, no notifications: what happened is in the History page.

> **Version 1.0.0.** Tested on one server so far (TrueNAS Community 25.10.8). It changes the
> apps of your NAS: start with every app set to wait for you, and read
> [Security](#security) first.

Release notes: [CHANGELOG.md](CHANGELOG.md).

## How it works

TrueNAS knows which apps have an update. truenas-app-updater asks it, classifies each update,
and at the scheduled time asks TrueNAS to apply the ones you allowed:

| Kind of update | Meaning |
|---|---|
| Newer image | same versions, a newer image for the same tag |
| catalog | the TrueNAS catalog item changed, the application did not |
| minor | the application changed inside the same major version |
| MAJOR | the first number of the application version changed |

A version that cannot be read as a number counts as MAJOR. What a scheduled run does with an
update depends on the choice made for that app:

| Choice | Newer image, catalog, minor | MAJOR |
|---|---|---|
| Always update by itself | applied | applied |
| Update by itself, except to a new major version | applied | waits for **Update now** |
| Never update by itself | waits for **Update now** | waits for **Update now** |
| Ignore | nothing | nothing |

## Requirements

- TrueNAS Community Edition 25.04 or newer, with apps. Developed against 25.10.
- A TrueNAS user with an API key (see below).

## Install

In the TrueNAS web interface:

1. Open **Apps**, then **Discover Apps**.
2. Press the **⋮** button beside **Custom App** and choose **Install via YAML**.
3. **Name**: `truenas-app-updater`.
4. **Custom Config**: paste the YAML below. It is used as it is.
5. Press **Save**. After a moment the app is listed under **Apps** as Running.

```yaml
services:
  truenas-app-updater:
    image: ghcr.io/mhpgaam/truenas-app-updater:latest
    container_name: truenas-app-updater   # the reset command relies on this name
    restart: unless-stopped
    logging:                        # the log holds only what was done to the apps
      driver: json-file
      options:
        max-size: "1m"
        max-file: "2"
    ports:
      - "8927:8927"                 # change the left-hand side to use another port
    volumes:
      - truenas-app-updater-data:/data

volumes:
  truenas-app-updater-data:
```

The same text is in [compose.yaml](compose.yaml).

Then open `http://NAS-ADDRESS:8927`. The page says that the connection to TrueNAS has not
been set up yet; that is the next step.

The image is public, so TrueNAS needs no registry sign-in to download it.

The port is the only thing you may want to change in the YAML: edit the **left** number of
`"8927:8927"`. TrueNAS does not pick a free port for an app installed from YAML; if the port
is taken, the app does not start. On any other Docker host: `docker compose up -d`.

## The API key

The updater signs in to TrueNAS as a user, with an API key of that user.

1. In TrueNAS open **Credentials → Users** and press **API Keys**. The page is called
   **User API Keys**.
2. Press **Add**.
3. **Name**: anything, for example `truenas-app-updater`. **Username**: the user the key
   belongs to. Leave **Non-expiring** ticked.
4. Press **Save**. TrueNAS shows the key **once**: copy it now.

You will type that user name and that key on the updater's Connection page.

### Which user

The key of an administrator, such as `truenas_admin`, works and is the quickest way to start.

To give the updater no more than it needs, create a user that can only manage apps and make
the key for that user instead:

1. **Credentials → Groups → Add**: a group, for example `app-updater`.
2. **Credentials → Groups → Privileges → Add**: a privilege for that local group, with the
   role that allows changing apps (`APPS_WRITE`; it includes reading them).
3. **Credentials → Users → Add**: a user, for example `updater`, member of that group. It
   needs no password login, no home directory and no shell.

## First use

1. **Connection.** Type the address of the NAS (`https://…`, the same address you open
   TrueNAS with), the user name and the API key. Leave "Verify the TrueNAS certificate" off
   for the self-signed certificate. Press **Test**: it must answer "Signed in. TrueNAS lists
   N apps." **Save** is unlocked only by a passed test of exactly the values on the screen.
2. **Apps.** Choose what happens to each app's updates. Everything starts as "never update
   by itself", so nothing changes until you decide.
3. **Schedule.** Choose the time zone, the days, the start time and the time after which no
   update starts. Then tick "Run on a schedule".
4. **Safety.** Optional snapshot of host paths and automatic rollback.

The **Status** page shows every app, the update it has and what the next run will do with
it. **Update now** updates that one app at once, whatever its setting and the time.

A careful way to start: leave every app waiting for you, update one or two with the button,
and only then let the unimportant ones update by themselves.

## What a run does

- It starts at the scheduled time. **Nothing is updated when the container starts**, and a
  run that could not start on time (the NAS was off) is not made up for later.
- Apps are updated strictly one after the other. The updater's own app is the last one,
  because updating it restarts the updater.
- After the "no update starts after" time, an update that is running is finished and the
  remaining apps are left for the next run.
- An app that was running must be running again within the time set on the Safety page
  (10 minutes by default). An app left stopped by TrueNAS is started once.
- Stopped apps are left alone, unless you clear that option on the Apps page.

## Snapshots and rollback

TrueNAS itself takes a snapshot of the storage it manages for an app (ix-volumes) before
every update. Two options, both off by default, add to that:

- **Snapshot of host paths.** Datasets you mounted into the app are included in the snapshot.
- **Automatic rollback.** If the app does not come back up in time, it is rolled back to the
  version it had, with its snapshot. Data written by the new version is lost. Without this
  option the app is left as it is and the run reports FAILED.

A rollback restores only what was in the snapshot. A database that lives somewhere else was
already migrated by the new version and stays migrated.

## Security

- **The page has no password.** Anyone who can reach the port can change the settings and
  update apps. Keep it on your LAN.
- The page is plain HTTP. **Never expose it to the internet**, directly or through a tunnel
  or reverse proxy without its own sign-in.
- The API key is stored on the host in `/data/config.json`, readable only by the container's
  user, and is never sent back to the browser.
- Forms are accepted only when they come from the updater's own pages, so another web site
  open in your browser cannot press its buttons.
- The updater talks to TrueNAS over TLS only. An `http://` address is refused, because
  TrueNAS revokes an API key that was sent without encryption.
- The container runs as an unprivileged user and mounts nothing from the host.

## Maintenance

**Update.** The updater updates itself: it is an app like the others, and it goes last in a
run. Set its own choice on the Apps page.

**Start over.** Erases every setting, the API key and the history:

```sh
docker exec truenas-app-updater python3 -m truenas_app_updater --reset-all
```

Then restart the app.

**Backup.** `/data/config.json` in the `truenas-app-updater-data` volume. It contains the
API key.

**Log.** `docker logs truenas-app-updater`, or the app's log in TrueNAS, shows one line per
app that was updated, and problems.

## Not included

By design: notifications, updates of TrueNAS itself, removal of old images, and a password
for the page. The interface is available in English and Brazilian Portuguese.

## Development

Python 3.11 or newer. The tests and the demo need no dependency:

```sh
python3 -m unittest discover -s tests
python3 -m truenas_app_updater --demo --data ./data     # the pages with a simulated NAS
```

To talk to a real TrueNAS, install its API client, at the version the image uses:

```sh
pip install https://github.com/truenas/api_client/archive/refs/tags/TS-25.10.8.tar.gz
python3 -m truenas_app_updater --data ./data
```

The image is built by GitHub Actions for `amd64` and `arm64` and published to
`ghcr.io/mhpgaam/truenas-app-updater`: every push to `develop` replaces `:latest`, and a tag
such as `v1.0.0` also publishes `:1.0.0`, which is never overwritten.

### Trying a new build on the NAS at once

TrueNAS looks for newer images only now and then. To run the image that was just built
without waiting for it:

1. **Apps → Configuration → Manage Container Images → Pull Image**: image name
   `ghcr.io/mhpgaam/truenas-app-updater`, tag `latest`. Press **Save**.
2. **Apps**, select `truenas-app-updater`, press **Edit** and then **Save** without changing
   anything. The app is recreated with the new image; its settings are kept.

The version in the footer of the page tells which build is running.

## Credits

The way of updating apps through the TrueNAS API (`app.upgrade` as a job, the redeploy of
apps that share an image, updating itself last) was learned from
[marvinvr/truenas-auto-update](https://github.com/marvinvr/truenas-auto-update) (MIT). This
project is a separate implementation and shares no code with it.

## License

[MIT](LICENSE)
