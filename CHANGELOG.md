# Release notes

Changes to truenas-app-updater, newest version first.
The version of a running instance is shown in the footer of every page.

## 1.0.0 (2026-12-12)

First version without the beta label. On a TrueNAS Community 25.10.8 server it has now
updated a real app both from the "Update now" button and from a scheduled run.

- Schedule: after saving with "Run on a schedule" unticked, the page says beside the
  confirmation that the schedule is off and nothing is updated by itself.
- History: a run that is still being made is shown as "running now", no longer as
  "not finished" with "No app had an update".

Not tested yet: a TrueNAS user restricted to the `APPS_WRITE` role, automatic rollback on
a real app, and this app updating itself.

## 0.0.0 beta (2026-12-12)

First version, for testing. It has updated real apps on one TrueNAS server only. Expect
rough edges, and settings that a later version may not read.
