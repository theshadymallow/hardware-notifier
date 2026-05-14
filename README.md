# Hardware Apartments — floor-1 listing notifier

Polls Hardware District's SightMap feed every hour and pushes a phone
notification (via [ntfy.sh](https://ntfy.sh)) when a floor-1 unit is newly
listed or its price changes. Also sends a silent (min-priority) heartbeat
on every no-change run so you can confirm the workflow is still alive.

## What it watches

- Endpoint: `https://sightmap.com/app/api/v1/zdqw9eg8po9/sightmaps/1363`
- Filter: `floor_id == "5803"` (Hardware District's floor 1)
- Source of truth: the `data.units` array — Hardware's leasing team flips a
  unit into this list the moment it becomes rentable in their Yardi PMS,
  often weeks before the move-in date.

## What it notifies on

| Change                                                      | Notify? |
| ----------------------------------------------------------- | ------- |
| Unit appears in the feed for the first time                 | ✅ yes  |
| Price changes on an already-listed unit (up or down)        | ✅ yes  |
| Move-in date shifts on an already-listed unit               | ❌ no   |
| Unit disappears (leased / pulled)                           | ❌ no   |
| First run after deploying — no prior snapshot               | ❌ no (records baseline) |

State lives in `snapshot.json`, which the workflow commits back to the repo
after each run so the next run knows the baseline.

## Setup

1. **Push this repo to GitHub.**

   ```sh
   gh repo create hardware-notifier --private --source=. --remote=origin --push
   ```

2. **Pick an ntfy topic.** Use something long and unguessable — anyone who
   knows the topic name can read your notifications. Example: `hardware-mr-9f8e2c`.

3. **Install the ntfy app** on your phone (iOS / Android), open it, and subscribe
   to that topic name.

4. **Add the topic as a GitHub Actions secret:**

   ```sh
   gh secret set NTFY_TOPIC --body "hardware-mr-9f8e2c"
   ```

   Optional secrets if you self-host ntfy or use a private instance:
   - `NTFY_SERVER` — e.g. `https://ntfy.example.com` (defaults to `https://ntfy.sh`)
   - `NTFY_TOKEN` — bearer token for access-controlled topics

5. **Enable Actions** in the repo's Settings → Actions if it isn't already on.

6. **Trigger a manual run to seed the baseline:**

   ```sh
   gh workflow run check.yml
   ```

   The first run records the current floor-1 units to `snapshot.json` without
   sending notifications. From then on, the 15-min cron picks up the diff.

## Running locally

```sh
pip install -r requirements.txt
NTFY_TOPIC=your-topic python check_units.py
```

Without `NTFY_TOPIC` set, the script prints what it *would* notify to stderr
and updates `snapshot.json` locally — useful for testing the diff logic.

To force notifications on the next real run, delete `snapshot.json` — but note
that since the first run records baseline silently, you won't get pings for
units that are *already* listed; only for units that appear *after* the
baseline.

## Files

- `check_units.py` — fetch, diff, notify, write snapshot
- `.github/workflows/check.yml` — 15-min cron + workflow_dispatch
- `snapshot.json` — committed state of last-seen floor-1 units
- `requirements.txt` — just `requests`
