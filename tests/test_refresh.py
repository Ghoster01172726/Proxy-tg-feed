"""Regression cases for the boundary between collected and published data."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from feedcheck import FeedError, MAX_BYTES, load_feed, select_records, write_feed

EXAMPLE = {"host": "node.example.org", "port": 443, "secret": "demo", "label": "Node"}


class RefreshTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "feed.json"
        self.path.write_bytes(b"previous contents")

    def test_selects_first_valid_record_and_preserves_order(self):
        second = dict(EXAMPLE, host="other.example.org.")
        rows = select_records([
            dict(EXAMPLE, secret=""),
            second,
            EXAMPLE,
            dict(EXAMPLE, host="NODE.EXAMPLE.ORG.", label="Changed"),
            dict(EXAMPLE, port=0),
        ])
        self.assertEqual(rows, [second, EXAMPLE])
        write_feed(self.path, rows)
        self.assertEqual(load_feed(self.path), rows)

    def test_ipv6_identity_normalizes_alternate_spellings(self):
        a = dict(EXAMPLE, host="2001:db8::1")
        b = dict(EXAMPLE, host="2001:0DB8:0:0:0:0:0:1")
        self.assertEqual(select_records([a, b]), [a])

    def test_no_valid_candidates_keeps_last_snapshot(self):
        for rows in ([], [dict(EXAMPLE, secret="")], [None, dict(EXAMPLE, host="..")]):
            with self.subTest(rows=rows), self.assertRaises(FeedError):
                write_feed(self.path, select_records(rows))
            self.assertEqual(self.path.read_bytes(), b"previous contents")

    def test_invalid_or_oversized_output_keeps_last_snapshot(self):
        for rows in ([], [dict(EXAMPLE, country="invalid")], [dict(EXAMPLE, label="x" * MAX_BYTES)]):
            with self.assertRaises(FeedError):
                write_feed(self.path, rows)
            self.assertEqual(self.path.read_bytes(), b"previous contents")

    def test_interrupted_write_keeps_last_snapshot_and_cleans_up(self):
        with patch.object(Path, "write_bytes", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                write_feed(self.path, [EXAMPLE])
        self.assertEqual(self.path.read_bytes(), b"previous contents")
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])


if __name__ == "__main__":
    unittest.main()
