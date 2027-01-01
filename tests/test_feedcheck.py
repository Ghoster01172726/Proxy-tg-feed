"""Exercise the feed contract using synthetic records and temporary files."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import feedcheck


def entry(**changes):
    return {
        "host": "relay.example.org",
        "port": 443,
        "secret": "test-token",
        "label": "Example relay",
        **changes,
    }


class ContractTests(unittest.TestCase):
    def test_supported_hosts_ports_and_optional_tag(self):
        records = [
            entry(host="relay", port=1),
            entry(host="relay-2.example.org", port=65535, country="GB"),
            entry(host="192.0.2.1"),
            entry(host="2001:db8::1", label="Тестовый узел"),
        ]
        self.assertIsNone(feedcheck.validate_feed(records))

    def test_requires_nonempty_array_of_objects(self):
        for data in (None, {}, "text", [], [42], [entry(), None]):
            with self.subTest(data=data), self.assertRaises(feedcheck.FeedError):
                feedcheck.validate_feed(data)

    def test_requires_known_fields(self):
        for key in entry():
            record = entry()
            del record[key]
            with self.subTest(missing=key), self.assertRaises(feedcheck.FeedError):
                feedcheck.validate_feed([record])
        with self.assertRaises(feedcheck.FeedError):
            feedcheck.validate_feed([entry(unexpected=True)])

    def test_rejects_bad_field_values(self):
        bad_values = {
            "host": [
                None, 123, "", "a..b", "-relay", "relay-", "a" * 64, "local host",
                "пример.org", "https://example.org", "example.org:443",
                "[::1]", "fe80::1%lo",
            ],
            "port": [None, True, 0, -1, 65536, 443.0, "443"],
            "secret": [None, [], "", "a b", "a\tb", "a\x00b"],
            "label": [None, 42, "", "a\nb", "a\x7fb"],
            "country": [None, False, "", "gb", "USA", "G1", "ÅB"],
        }
        for key, values in bad_values.items():
            for value in values:
                with self.subTest(field=key, value=value), self.assertRaises(feedcheck.FeedError):
                    feedcheck.validate_feed([entry(**{key: value})])

    def test_identity_ignores_host_case_label_and_country(self):
        duplicate = entry(host="RELAY.EXAMPLE.ORG", label="New", country="NL")
        with self.assertRaises(feedcheck.FeedError):
            feedcheck.validate_feed([entry(), duplicate])
        feedcheck.validate_feed([entry(), entry(port=444), entry(secret="different")])


class FileTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name) / "sample.json"

    def test_load_applies_contract(self):
        with self.assertRaises(feedcheck.FeedError):
            feedcheck.load_feed(self.path)
        self.path.write_text("[]", encoding="utf-8")
        with self.assertRaises(feedcheck.FeedError):
            feedcheck.load_feed(self.path)

    def test_rejects_invalid_json_and_duplicate_keys(self):
        good = json.dumps([entry()]).encode()
        for raw in (
            b"[{", good.replace(b"Example", b"\xff"), good.replace(b"443", b'444, "port": 443'),
            good.replace(b"443", b"NaN"), good.replace(b"443", b"Infinity"),
        ):
            self.path.write_bytes(raw)
            with self.subTest(raw=raw), self.assertRaises(feedcheck.FeedError):
                feedcheck.load_feed(self.path)

    def test_size_limit_in_bytes(self):
        raw = json.dumps([entry()]).encode().ljust(2 * 1024 * 1024)
        self.path.write_bytes(raw)
        self.assertEqual(feedcheck.load_feed(self.path), [entry()])
        self.path.write_bytes(raw + b" ")
        with self.assertRaises(feedcheck.FeedError):
            feedcheck.load_feed(self.path)

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-B", feedcheck.__file__, self.path, *args],
            capture_output=True, text=True, timeout=10,
        )

    def test_summary_and_comparison(self):
        old = self.path.with_name("old.json")
        old.write_text(json.dumps([entry(), entry(port=444)]), encoding="utf-8")
        current = [
            entry(host="RELAY.EXAMPLE.ORG", label="New", country="GB"),
            entry(port=444, secret="changed"),
            entry(port=445),
        ]
        self.path.write_text(json.dumps(current), encoding="utf-8")
        result = self.cli("--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"entries": 3, "tagged": 1})
        result = self.cli("--compare", old, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = {"entries": 3, "tagged": 1, "added": 2, "removed": 1}
        self.assertEqual(json.loads(result.stdout), expected)

    def test_cli_omits_record_values_even_on_error(self):
        for records, code in (([entry()], 0), ([entry(), entry()], 1), ([entry(port=0)], 1)):
            self.path.write_text(json.dumps(records), encoding="utf-8")
            with self.subTest(records=records):
                result = self.cli()
                self.assertEqual(result.returncode, code, result.stderr)
                output = result.stdout + result.stderr
                self.assertNotIn("Traceback", output)
                for key in ("host", "secret", "label"):
                    self.assertNotIn(entry()[key], output)


if __name__ == "__main__":
    unittest.main()
