"""Validate and compare Proxy TG snapshots offline. Requires Python 3.10+."""

import argparse
import ipaddress
import json
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

MAX_BYTES = 2 * 1024 * 1024
REQUIRED = {"host", "port", "secret", "label"}
ALLOWED = REQUIRED | {"country"}
DNS_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")


class FeedError(ValueError):
    """Invalid snapshot. Messages contain no values from the input."""


def _host_key(host: str) -> str:
    if "%" not in host:
        try:
            return str(ipaddress.ip_address(host))
        except ValueError:
            pass
    # An absolute DNS name can end in one root dot. Ignore it for identity.
    host = host.removesuffix(".")
    # Reject malformed IPv4 instead of treating it as a series of DNS labels.
    if (
        len(host) > 253
        or re.fullmatch(r"[0-9.]+", host)
        or not all(DNS_LABEL.fullmatch(part) for part in host.split("."))
    ):
        raise FeedError("invalid host")
    return host.lower()


def _key(row: dict) -> tuple[str, int, str]:
    return _host_key(row["host"]), row["port"], row["secret"]


def _check_record(row: object) -> tuple[str, int, str]:
    if not isinstance(row, dict):
        raise FeedError("expected an object")
    missing = REQUIRED.difference(row)
    if missing:
        raise FeedError("missing " + ", ".join(sorted(missing)))
    if row.keys() - ALLOWED:
        raise FeedError("unexpected field")
    for field in ("host", "label", "secret"):
        value = row[field]
        if (
            not isinstance(value, str)
            or not value.strip()
            or any(unicodedata.category(c) in {"Cc", "Cs"} for c in value)
        ):
            raise FeedError(f"invalid {field}")
    if any(c.isspace() for c in row["secret"]):
        raise FeedError("whitespace in secret")
    if type(row["port"]) is not int or not 1 <= row["port"] <= 65535:
        raise FeedError("port must be an integer from 1 to 65535")
    if "country" in row and (
        not isinstance(row["country"], str)
        or not re.fullmatch(r"[A-Z]{2}", row["country"])
    ):
        raise FeedError("country must be two uppercase ASCII letters")
    return _key(row)


def validate_feed(data: object) -> None:
    """Check a decoded snapshot. Record numbers start at one."""
    if not isinstance(data, list) or not data:
        raise FeedError("expected a non-empty array")
    seen = {}
    for number, row in enumerate(data, 1):
        try:
            key = _check_record(row)
        except FeedError as exc:
            raise FeedError(f"record {number}: {exc}") from None
        if key in seen:
            raise FeedError(f"record {number}: duplicate of record {seen[key]}")
        seen[key] = number


def select_records(candidates: list) -> list[dict]:
    """Keep the first valid occurrence of each key, preserving input order."""
    unique = {}
    for row in candidates:
        try:
            key = _check_record(row)
        except FeedError:
            continue
        unique.setdefault(key, row)
    if not unique:
        raise FeedError("no valid records; keeping previous snapshot")
    return list(unique.values())


def write_feed(path: Path, rows: list[dict]) -> None:
    """Replace the snapshot only after validation and a complete write."""
    validate_feed(rows)
    raw = json.dumps(rows).encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise FeedError("file exceeds 2 MiB")
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        candidate = Path(temp) / "snapshot.json"
        candidate.write_bytes(raw)
        candidate.replace(path)


def _unique_fields(pairs: list) -> dict:
    item = dict(pairs)
    if len(item) != len(pairs):
        raise FeedError("duplicate JSON field")
    return item


def _reject_constant(_value: str) -> None:
    raise FeedError("non-finite JSON number")


def load_feed(path: Path) -> list[dict]:
    """Read one bounded, UTF-8 encoded JSON file and validate its records."""
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    except OSError:
        raise FeedError("cannot read file") from None
    if len(raw) > MAX_BYTES:
        raise FeedError("file exceeds 2 MiB")
    try:
        data = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_fields,
            parse_constant=_reject_constant,
        )
    except FeedError:
        raise
    except (ValueError, RecursionError):
        raise FeedError("invalid UTF-8 JSON") from None
    validate_feed(data)
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="snapshot to validate")
    parser.add_argument("--compare", type=Path, metavar="PREVIOUS", help="compare membership")
    parser.add_argument("--json", action="store_true", help="print counts as JSON")
    args = parser.parse_args()
    source = "input"
    try:
        rows = load_feed(args.input)
        counts = {"entries": len(rows), "tagged": sum("country" in r for r in rows)}
        if args.compare is not None:
            source = "previous snapshot"
            before = {_key(row) for row in load_feed(args.compare)}
            after = {_key(row) for row in rows}
            counts.update(added=len(after - before), removed=len(before - after))
    except FeedError as exc:
        print(f"{source}: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(counts))
    else:
        print("  ".join(f"{key}={value}" for key, value in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
