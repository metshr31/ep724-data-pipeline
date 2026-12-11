"""Build and deliver one EP724 week without changing the historical workbook."""
import argparse
from copy import copy
import datetime as dt
from email.message import EmailMessage
import json
import math
import os
from pathlib import Path
import smtplib
import ssl
from zoneinfo import ZoneInfo
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook
from ep724_processor import ROOT, WeekNotPublished, convert, get_records, mapping

STATE = ROOT / "ep724-delivery-state.json"
MASTER = ROOT / "EP724 Master.xlsx"
OUT = ROOT / "output"
EASTERN = ZoneInfo("America/New_York")


def expected_friday(today):
    """Most recent Wednesday's report describes the preceding Friday."""
    wednesday = today - dt.timedelta(days=(today.weekday() - 2) % 7)
    return wednesday - dt.timedelta(days=5)


def last_sent(path):
    if not path.exists():
        return None
    return dt.date.fromisoformat(json.loads(path.read_text())["period_end"])


def save_sent(path, week):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"period_end": week.isoformat()}, indent=2) + "\n")
    tmp.replace(path)


def write_week(master, destination, date, values):
    source = load_workbook(master, read_only=True)
    try:
        ws = source["Sheet1"]
        w = Workbook()
        target = w.active
        target.title = "Sheet1"
        target.freeze_panes = "G2"
        widths = (24, 14, 32, 34, 32, 30, 16)
        for col, width in zip("ABCDEFG", widths):
            target.column_dimensions[col].width = width
        count = 0
        for n, row in enumerate(ws.iter_rows(min_row=1, max_row=3839, max_col=7), 1):
            count += 1
            for j, cell in enumerate(row[:6], 1):
                out = target.cell(n, j, cell.value)
                if cell.value is not None:
                    out.data_type = cell.data_type
                copy_style(cell, out)
            out = target.cell(n, 7, date if n == 1 else values[n])
            copy_style(row[6], out)
            if n == 1 and out.number_format == "General":
                out.number_format = "yyyy-mm-dd"
        if count != 3839:
            raise ValueError("The legacy template did not supply 3,839 rows")
        destination.parent.mkdir(parents=True, exist_ok=True)
        w.save(destination)
    finally:
        source.close()


def copy_style(source, target):
    if getattr(source, "has_style", False):
        for field in ("font", "fill", "border", "alignment", "protection", "number_format"):
            setattr(target, field, copy(getattr(source, field)))


def validate_week(file, expected_date, values):
    """Fail before SMTP if the generated workbook cannot be read as intended."""
    with ZipFile(file) as archive:
        corrupt_entry = archive.testzip()
        if corrupt_entry is not None:
            raise ValueError(f"Corrupt XLSX member: {corrupt_entry}")
    workbook = load_workbook(file, read_only=True)
    try:
        if workbook.sheetnames != ["Sheet1"]:
            raise ValueError("Weekly workbook must contain only Sheet1")
        sheet = workbook["Sheet1"]
        if (sheet.max_row, sheet.max_column) != (3839, 7):
            raise ValueError("Weekly workbook must contain 3,839 rows and columns A–G only")
        week_cells = sheet.iter_rows(min_col=7, max_col=7, values_only=True)
        (report_date,) = next(week_cells)
        if isinstance(report_date, dt.datetime):
            report_date = report_date.date()
        if report_date != expected_date:
            raise ValueError("Weekly workbook G1 does not match the report date")
        for row, (actual,) in enumerate(week_cells, 2):
            expected = values[row]
            if expected is None:
                if actual is None:
                    continue
            elif isinstance(actual, (int, float)) and not isinstance(actual, bool):
                if math.isclose(actual, expected, rel_tol=1e-12):
                    continue
            raise ValueError(f"Weekly workbook G{row} does not match the converted data")
    finally:
        workbook.close()


def make_email(file, report, sender, recipient):
    date = report["report_date"]
    msg = EmailMessage()
    msg["From"], msg["To"] = sender, recipient
    msg["Subject"] = f"EP724 weekly data: {date}"
    # Stable for the same period. SMTP retry cannot guarantee exactly-once delivery.
    msg["Message-ID"] = f"<ep724-{report['period_end']}@{sender.rsplit('@', 1)[-1]}>"
    msg.set_content(
        f"Attached: the EP724 report dated {date} (week ending {report['period_end']}).\n"
        f"{report['critical_passed']} required intermodal checks passed.\n"
        "The workbook contains the original row labels and one week of data.\n"
    )
    msg.add_attachment(file.read_bytes(), maintype="application",
                       subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       filename=file.name)
    return msg


def send(file, report):
    sender, recipient = os.environ["SENDER_EMAIL"], os.environ["RECEIVER_EMAIL"]
    msg = make_email(file, report, sender, recipient)
    host = os.getenv("SMTP_HOST") or "smtp.mail.yahoo.com"
    port = int(os.getenv("SMTP_PORT") or "465")
    with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=120) as smtp:
        smtp.login(sender, os.environ["APP_PASSWORD"])
        refused = smtp.send_message(msg)
        if refused:
            raise RuntimeError("SMTP did not accept the configured recipient")


def run(*, week=None, dry_run=False, scheduled=False, final=False,
        today=None, state=STATE, master=MASTER, out=OUT):
    today = today or dt.datetime.now(EASTERN).date()
    target = expected_friday(today) if scheduled else week
    if target is not None and target.weekday() != 4:
        raise ValueError("Week must be a Friday period end")
    prior = None if dry_run else last_sent(state)
    if prior is not None and target is not None and target <= prior:
        print(f"Week ending {target} already emailed; no send.")
        return "already_sent"
    try:
        data = get_records(target.isoformat() if target else None)
    except WeekNotPublished:
        if scheduled and not final:
            print(f"::warning::EP724 week ending {target} is not available; waiting for the next scheduled retry.")
            return "waiting"
        raise
    date, values, report = convert(data, mapping())
    period = dt.date.fromisoformat(report["period_end"])
    if target is not None and period != target:
        raise ValueError("Portal data is not for the requested Friday")
    if prior is not None and period <= prior:
        print(f"Week ending {period} already emailed; no send.")
        return "already_sent"
    if report["critical_missing"]:
        raise ValueError(f"Critical intermodal rows missing: {report['critical_missing']}")
    file = out / f"EP724 Weekly {date}.xlsx"
    write_week(master, file, date, values)
    validate_week(file, date, values)
    (out / "validation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"Prepared {file.name}: {report['source_records']} source rows, {report['critical_passed']} critical checks passed.")
    if dry_run:
        print("Dry run only: no email and no delivery-state change.")
        return "dry_run"
    send(file, report)
    save_sent(state, period)
    print(f"Email sent for {date}; delivery state updated.")
    return "sent"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--week", type=dt.date.fromisoformat)
    p.add_argument("--scheduled", action="store_true")
    p.add_argument("--final", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    if args.week and args.scheduled:
        p.error("--week and --scheduled cannot be combined")
    if args.final and not args.scheduled:
        p.error("--final requires --scheduled")
    run(week=args.week, scheduled=args.scheduled, final=args.final, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
