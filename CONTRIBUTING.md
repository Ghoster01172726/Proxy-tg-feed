# Contributing to Proxy TG Feed

## Reproduce the problem offline

Use a synthetic record from the [format example](README.md#snapshot-format). For an issue, include the Python version, command, expected result and actual error. Replace live hosts, tokens, labels and any personal data with invented values. Do not upload a production feed, APK or credentials to an issue.

## Prepare a change

1. Use Python 3.10+ and a branch based on the latest main branch.
2. Add a regression test using synthetic data. Use a temporary directory for file writes. Tests must work without network access.
3. Keep the existing field names and types compatible with Android consumers. Explain any proposed format change before changing a required field.
4. Run both checks from the repository root.

```sh
python3 -m unittest discover -s tests -v
python3 feedcheck.py proxies.json --json
```

In a pull request, describe the failure, the fix and the checks you ran. Keep generated snapshots, downloaded data and binaries out of code changes. If a checked-in snapshot fails, report its commit and record number rather than copying the record.

## Review a refresh failure

Check the [run history](https://github.com/Ghoster01172726/Proxy-tg-feed/actions/workflows/refresh.yml) and identify which step failed. Verify the last published file with the checker. For a parser change, reproduce the input shape with a synthetic fixture and check both partial failures and an empty result. Keep the last good file available until a replacement passes validation.
