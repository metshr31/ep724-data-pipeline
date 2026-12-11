import datetime as dt
from email import policy
from email.parser import BytesParser
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from openpyxl import Workbook, load_workbook
import ep724_weekly as w


class WeeklyTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.opts = dict(state=root / "state.json", master=root / "master.xlsx",
                         out=root / "out", today=dt.date(2026, 12, 11))
        self.date = dt.date(2026, 12, 9)
        self.week = dt.date(2026, 12, 4)
        self.report = {"report_date": "2026-12-09", "period_end": "2026-12-04",
                       "source_records": 2920, "critical_passed": 84, "critical_missing": []}

    def test_expected_period_through_weekend(self):
        for d in (9, 10, 11, 12, 13, 14, 15):
            self.assertEqual(w.expected_friday(dt.date(2026, 12, d)), self.week)
        self.assertEqual(w.expected_friday(dt.date(2026, 12, 16)), dt.date(2026, 12, 11))

    def test_exact_week_and_missing_behaviors(self):
        with patch.object(w, "get_records", side_effect=w.WeekNotPublished()), patch.object(w, "send") as mail:
            self.assertEqual(w.run(scheduled=True, **self.opts), "waiting")
            with self.assertRaises(w.WeekNotPublished):
                w.run(scheduled=True, final=True, **self.opts)
            mail.assert_not_called()

    def test_one_attachment_and_original_labels(self):
        source = Workbook()
        source.active.title = "Sheet1"
        source.active["A1"], source.active["F1"] = "Railroad/Region", "Sub-Variable"
        source.active["G1"], source.active["H2"] = dt.date(2026, 12, 2), 42
        source.active["A3839"] = "last label"
        master = self.opts["master"]
        source.save(master)
        before = hashlib.sha256(master.read_bytes()).digest()
        file = self.opts["out"] / "EP724 Weekly 2026-12-09.xlsx"
        values = dict.fromkeys(range(2, 3840))
        values[2] = 0
        w.write_week(master, file, self.date, values)
        w.validate_week(file, self.date, values)
        result = load_workbook(file, read_only=True)
        try:
            s = result["Sheet1"]
            self.assertEqual((s.max_row, s.max_column), (3839, 7))
            self.assertEqual(s["A1"].value, "Railroad/Region")
            self.assertEqual(s["F1"].value, "Sub-Variable")
            self.assertEqual(s["G1"].value.date(), self.date)
            self.assertEqual(s["G2"].value, 0)
            self.assertIsNone(s["G3"].value)
            self.assertEqual(s["A3839"].value, "last label")
        finally:
            result.close()
        self.assertEqual(hashlib.sha256(master.read_bytes()).digest(), before)
        msg = w.make_email(file, self.report, "sender@example.com", "receiver@example.com")
        parsed = BytesParser(policy=policy.default).parsebytes(msg.as_bytes(policy=policy.SMTP))
        (attachment,) = parsed.iter_attachments()
        self.assertEqual(attachment.get_filename(), file.name)
        self.assertEqual(attachment.get_content_type(),
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertEqual(attachment.get_payload(decode=True), file.read_bytes())
        with self.assertRaisesRegex(ValueError, "G1 does not match"):
            w.validate_week(file, self.date + dt.timedelta(days=7), values)
        with self.assertRaisesRegex(ValueError, "G2 does not match"):
            w.validate_week(file, self.date, {**values, 2: None})

    def test_malformed_workbook_blocks_send_and_state(self):
        def write_bad_workbook(_master, file, _date, _values):
            file.parent.mkdir()
            file.write_bytes(b"not an XLSX")

        with patch.object(w, "get_records", return_value=[1]), patch.object(w, "mapping"), \
                patch.object(w, "convert", return_value=(self.date, {}, self.report)), \
                patch.object(w, "write_week", side_effect=write_bad_workbook), \
                patch.object(w, "send") as mail:
            from zipfile import BadZipFile
            with self.assertRaises(BadZipFile):
                w.run(scheduled=True, **self.opts)
        mail.assert_not_called()
        self.assertFalse(self.opts["state"].exists())

    def test_no_duplicate_and_state_only_after_send(self):
        mock_write = Mock(side_effect=lambda m, f, d, v: f.parent.mkdir(parents=True, exist_ok=True))
        with patch.object(w, "get_records", return_value=[1]) as read, patch.object(w, "mapping"), \
                patch.object(w, "convert", return_value=(self.date, {}, self.report)), \
                patch.object(w, "write_week", mock_write), patch.object(w, "validate_week"), \
                patch.object(w, "send") as send:
            send.side_effect = RuntimeError("SMTP failure")
            with self.assertRaisesRegex(RuntimeError, "SMTP failure"):
                w.run(scheduled=True, **self.opts)
            self.assertFalse(self.opts["state"].exists())
            send.side_effect = None
            self.assertEqual(w.run(scheduled=True, **self.opts), "sent")
            send.reset_mock()
            read.reset_mock()
            self.assertEqual(w.run(scheduled=True, **self.opts), "already_sent")
            send.assert_not_called()
            read.assert_not_called()
            self.assertEqual(w.last_sent(self.opts["state"]), self.week)
            self.assertEqual(w.run(scheduled=True, dry_run=True, **self.opts), "dry_run")
            send.assert_not_called()

    def test_no_send_for_wrong_week_or_missing_critical_data(self):
        with patch.object(w, "get_records", return_value=[1]), patch.object(w, "mapping"), \
                patch.object(w, "convert") as conv, patch.object(w, "send") as send:
            conv.return_value = (self.date, {}, {**self.report, "period_end": "2026-11-27"})
            with self.assertRaisesRegex(ValueError, "requested Friday"):
                w.run(scheduled=True, **self.opts)
            conv.return_value = (self.date, {}, {**self.report, "critical_missing": [8]})
            with self.assertRaisesRegex(ValueError, "Critical intermodal"):
                w.run(scheduled=True, **self.opts)
            send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
