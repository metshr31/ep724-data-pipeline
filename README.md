# EP724 weekly delivery

This workflow fetches one reporting week from the Surface Transportation Board's
[EP724 API](https://opendata.stb.gov/explore/assets/ep724-public-data/api/).
It emails a single XLSX with `Sheet1` in the legacy row order: labels in A–F,
and one report-date column in G. The historical master and row crosswalk are
read-only templates. Chicago and other unavailable series remain blank, and
numeric zero is kept. An export must match the API row count and pass all
required intermodal checks before it is eligible for delivery.

## Schedule and retry

- First check Wednesday at 5:35 p.m. Eastern, with Thursday and Friday
  retries at the same time. Only the Friday period-end associated with
  the current Wednesday report qualifies for these scheduled checks.
- A missing week on Wednesday or Thursday is logged as waiting. The Friday
  check fails in Actions if the data are still absent; GitHub failure
  notifications depend on the account's Actions notification settings.
- A successful SMTP send advances `ep724-delivery-state.json`; subsequent
  checks skip the same or any earlier week. Only this date file is committed.
  If SMTP accepts mail but saving the date to GitHub fails, verify the inbox
  and run log before retrying; delivery and the Git push are not atomic.
- The first run does not infer past delivery from the historical workbook.
  If the intended reporting week was already mailed under the old workflow,
  seed the date file from confirmed delivery before enabling the new workflow.
- GitHub can delay or miss schedule events. If needed, manually dispatch from
  the default branch. `dry_run` defaults to true. Optionally supply a specific
  Friday date; leave it blank to query the latest week. Turning dry run off
  permits delivery to the already configured recipient and a delivery date update.

Uses the existing `SENDER_EMAIL`, `RECEIVER_EMAIL`, `APP_PASSWORD` and optional
`STB_API_KEY` secrets. `SMTP_HOST` and `SMTP_PORT` are optional repository
variables. Never commit credentials. Pull-request validation uses no secrets
and sends no mail.

## Local checks (no email)

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python ep724_weekly.py --week 2026-12-04 --dry-run
```

The older consolidated workbook tools are kept for manual use; the scheduled
workflow does not run them or modify the historical workbook.
