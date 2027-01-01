# Proxy TG Feed

[Русская документация](README.ru.md) · [Refresh history](https://github.com/Ghoster01172726/Proxy-tg-feed/actions/workflows/refresh.yml) · [Contributing](CONTRIBUTING.md)

Proxy TG for Android uses [proxies.json](proxies.json) as a fallback when a direct fetch fails. The snapshot contains third-party MTProto listings. This repository maintains the feed and a small Python tool for validating snapshots and comparing changes offline.

## Check a snapshot

Use Python 3.10 or later. The checker uses only the standard library, makes no network requests and leaves the input files untouched. Run these commands from the repository root.

```sh
python3 feedcheck.py proxies.json
python3 feedcheck.py proxies.json --json
```

To see how membership changed, save a previous snapshot and compare it with the current one. This example uses the most recent earlier revision of the file in a full Git checkout.

```sh
git show "$(git log -2 --format=%H -- proxies.json | tail -1):proxies.json" > previous.json
python3 feedcheck.py proxies.json --compare previous.json --json
```

Example output for two small snapshots

```json
{"entries": 3, "tagged": 2, "added": 1, "removed": 0}
```

`tagged` counts records with a country code. Changes to a label or country do not count as additions or removals. Changing a secret replaces the record. The checker prints counts or an error with a record number where possible. It never echoes record values. Exit codes are 0 for success, 1 for an invalid or unreadable file and 2 for incorrect arguments.

## Snapshot format

The input must be a non-empty UTF-8 JSON array up to 2 MiB. This synthetic record illustrates the format.

```json
[
  {
    "host": "node.example.org",
    "port": 443,
    "secret": "demo-only",
    "label": "Example node",
    "country": "GB"
  }
]
```

| Field | Rule |
| --- | --- |
| `host` | ASCII DNS name with an optional final dot, IPv4 address or unbracketed IPv6 address without a scope ID |
| `port` | Integer from 1 through 65535 |
| `secret` | Non-empty string without whitespace |
| `label` | String with at least one non-whitespace character |
| `country` | Optional two-letter uppercase ASCII code |

Unknown fields, repeated JSON keys, control characters in strings and duplicate records are rejected. Identity uses the normalized host, port and exact secret. DNS name comparisons ignore case and a trailing dot. Equivalent IP spellings compare equal. Validation checks structure only. It cannot verify a server's identity, reachability, location or trustworthiness.

## Using the checker in Python

```python
from pathlib import Path
from feedcheck import FeedError, load_feed

try:
    records = load_feed(Path("proxies.json"))
except FeedError as error:
    raise SystemExit(str(error))
print(len(records))
```

Use `validate_feed(rows)` to check a decoded list. For a producer, `select_records(candidates)` keeps the first valid occurrence of each record in input order and fails if none survive. Pass the result to `write_feed(path, rows)` to validate it again and replace the destination atomically. Neither function modifies its input records.

## Refresh and tests

The [refresh workflow](.github/workflows/refresh.yml) reads public posts from ProxyMTProto and mtpro_xyz. It is scheduled for 00:00 UTC on odd calendar dates and can also run manually. Country tags are optional, approximate metadata. Clients should handle missing tags and keep their last usable snapshot if an update fails validation.

```sh
python3 -m unittest discover -s tests -v
```

The [tests](tests/) use synthetic records and temporary files. They cover malformed input, duplicate handling, comparison counts and preservation of the old file after an interrupted write.

## License

The [MIT License](LICENSE) covers this project's source code, workflow definitions, tests and documentation only. It excludes the APK, the generated feed and third-party data. The Android application source is outside the scope of this repository.
