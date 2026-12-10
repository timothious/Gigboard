# Gigboard runbook

Commands assume the repository folder and the stack started with `make up`.

## Backups

- **Automatic:** a backup is taken every day (checked hourly) and verified. Retention keeps everything from the
  last 14 days, then the newest backup of each of the 8 weeks before that.
- **Manual:** Settings → Data & backups → *Back up now*, or `make backup`.
- **Before risky steps:** a backup is taken automatically before every schema upgrade, restore and wipe.
- **Contents:** `pg_dump` of the database plus every attached file, with a manifest of SHA-256 checksums. They live
  in the `backups` Docker volume. *Verify* checks the checksums, that `pg_restore` can read the dump and that every
  attachment is present and intact.
- **Encryption:** turn on *Encrypt backups* to encrypt new backups with a key derived from `SECRET_KEY`.
- **Off-site copy:** use *Download* (a ZIP) and keep it somewhere else, together with a copy of `.env`.

## Restore

1. Settings → Data & backups → *Restore* on the backup you want, then type `RESTORE`.
2. Gigboard verifies the backup, takes a snapshot of the current state, replaces the database and files, upgrades
   the schema if the backup is older, and checks every attachment. Sign in again if asked.
3. To undo, restore the `Pre restore` snapshot the same way.

**On a new machine:** set up `.env` with the old `SECRET_KEY`, run `make up`, create a temporary account,
then Settings → Data & backups → *Add a backup file* (the downloaded ZIP) and restore it. Your old account
comes back with it.

**Without the web app:** copy the backup folder into the volume and run
`docker compose exec backend python -m app.cli verify-backup <backup-id>`. A restore through the API is the
supported path because it takes the snapshot first.

## Upgrades

```bash
git pull
make up
```

The backend applies database migrations on start, after an automatic `pre_migration` backup. Migrations
only move forward; to go back, restore that backup with the previous version of the code.

## Gmail (optional)

1. In Google Cloud, create a project, enable the Gmail API and create an OAuth client of type *Web application*.
2. Add the redirect URI shown in Integrations → Gmail → Settings:
   `<PUBLIC_URL>/api/v1/integrations/gmail/oauth/callback`. `PUBLIC_URL` defaults to `http://localhost:18480`; set it
   in `.env` if you open Gigboard at another address.
3. Publish the consent screen as *In production* for personal use. In *Testing* mode Google expires the access
   every 7 days and you would reconnect weekly.
4. Enter the client id and secret in Gigboard, then *Connect to Google*. Access is read-only; nothing is sent,
   changed or deleted in your mailbox. Imported emails wait in the Review inbox until you accept them.

## Planner and finance notes

- **Repeating tasks:** set *Repeats* on a task. Finishing it (tick it, or drag it to Completed) creates the next one: the same
  title, notes, estimate and an unchecked copy of the checklist, due one interval after the old due date (or the next interval
  after today if you finished late). Reopening a finished task does not remove the one already created.
- **Subtasks** have one level and follow their parent's project and milestone. Deleting the parent deletes them; tracked time is kept.
- **Calendar:** drag a task, milestone, project deadline, lead follow-up or reminder to another day to change its date.
  Invoices and interviews do not move this way. Reminders are yours: add them from the calendar; done ones leave it.
- **Changing an exchange rate:** Payments and Expenses have *Change rate*. It asks for a reason and writes the old and new rate to
  the record's history. An issued invoice's rate cannot change: void it and issue a new one.
- **Other currencies:** the currency picker on Overview, Revenue and Analytics converts totals with the latest rate you have stored
  in Settings → Currencies & rates (in either direction). Without a rate it says so.
- **Tax summary:** Reports → Tax summary gives tax charged, money received and expenses by month. It is informational, not tax advice.

## Security

- Two-step sign-in: Settings → Security. Keep the backup codes; each works once.
- Forgotten password: `docker compose exec backend python -m app.cli reset-password` (signs out every session).
- The security log (Settings → Security) records sign-ins, failures, password and two-step changes, backups,
  restores, exports, wipes and integration connections.
- Rotating `SECRET_KEY` signs everyone out and makes saved Gmail access, the two-step secret and encrypted backups
  unreadable: reconnect Gmail, set up two-step sign-in again, and keep the old key while you still need old
  encrypted backups.

## Troubleshooting

| Symptom | Check |
|---|---|
| Web page does not load | `make ps`; the backend must be *healthy*. `make logs` shows why it is not. |
| Backend restarting | A migration failed: read `make logs`, fix, restart. The pre-migration backup is in the list. |
| Gmail shows *needs reauth* | Access was revoked or expired: *Connect to Google* again. |
| Gmail shows *paused* | Google kept failing; it retries by itself after 15 minutes. |
| "Too many requests" | Rate limits: 300 requests a minute, 10 a minute for backups, restores, exports and syncs. Wait a minute. |
