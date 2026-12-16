import contextlib
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import data_integrity as audit


class DataIntegrityTest(unittest.TestCase):
    def setUp(self):
        self.source = ["raw", 2, "2026-12-21", None]
        self.job = dict(job="review", event="approved", decision="APPROVED", raw="raw",
                        version=2, parent=None, stale_hold=False)
        self.receipt = ["approved", "NEW_VERSION", "raw", 2]
        self.notice = dict(id="notice", into=None, hidden=False, version=1, raw="raw", raw_version=2,
                           end="2026-12-21", closed=None, status="APPLYING", start_on="2026-12-20",
                           end_on="2026-12-21", windows=[], applications=1, detached=False,
                           missing_location=False, location_failed=False, invalid_pair=False, pdf=["a"])

    def issues(self, *other):
        return audit.inspect([self.source], [self.job], [self.receipt], [self.notice, *other])["issues"]

    def test_clean_and_valid_closed_override(self):
        self.assertEqual({}, self.issues())
        self.notice.update(end="2026-12-20", closed="2026-12-20", status="CLOSED")
        self.assertEqual({}, self.issues())
        self.notice["status"] = "APPLYING"
        self.assertEqual({"closure_status"}, set(self.issues()))

    def test_window_deadline_and_current_collector_version(self):
        self.notice.update(windows=["2026-12-20", "2026-12-21"], applications=2, end_on="2026-12-20")
        self.assertEqual({}, self.issues())
        self.notice.update(end="2026-12-20")
        self.assertEqual({"published_deadline", "agency_deadline_review"}, set(self.issues()))
        self.source[1] = 3
        self.assertEqual({"published_deadline"}, set(self.issues()))
        self.notice.update(end=None, windows=["2026-12-21", None])
        self.assertEqual({}, self.issues())

    def test_rejected_hold_or_unapplied_approval(self):
        self.receipt[1] = "HELD"
        self.assertEqual({"approval_not_applied"}, set(self.issues()))
        self.job.update(decision="REJECTED", stale_hold=True)
        self.assertEqual({"decided_hold"}, set(self.issues()))
        self.job.update(decision="PENDING", stale_hold=False)
        self.source[3] = "parent"
        self.assertEqual({"correction_parent"}, set(self.issues()))

    def test_merge_locations_and_hidden_source(self):
        child = dict(self.notice, id="child", into="notice")
        self.assertEqual({}, self.issues(child))
        child.update(pdf=["other"])
        self.assertEqual({"merge_document_review"}, set(self.issues(child)))
        self.notice.update(hidden=True, missing_location=True)
        self.assertEqual({"invalid_merge"}, set(self.issues(child)))
        self.notice.update(hidden=False, detached=True)
        child["invalid_pair"] = True
        self.assertEqual({"invalid_merge", "missing_location", "unlinked_source"}, set(self.issues(child)))

    def test_query_is_read_only_and_bounded(self):
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "[]\n")) as run:
            audit.read("api", audit.NOTICES, "local-test")
        self.assertIn("default_transaction_read_only=on", " ".join(run.call_args.args[0]))
        self.assertIn("BEGIN READ ONLY", run.call_args.kwargs["input"])
        self.assertTrue(run.call_args.kwargs["check"])
        self.assertLessEqual(run.call_args.kwargs["timeout"], 30)

    def test_skips_no_empty_or_failed_run_as_success(self):
        with patch.object(sys, "argv", ["data_integrity.py"]):
            with patch.object(audit, "read", return_value=[]), contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(2, audit.main())
                self.assertEqual("EMPTY", json.loads(output.getvalue())["status"])
            with patch.object(audit, "read", side_effect=OSError("private")), contextlib.redirect_stderr(io.StringIO()) as error:
                self.assertEqual(2, audit.main())
                self.assertNotIn("private", error.getvalue())
