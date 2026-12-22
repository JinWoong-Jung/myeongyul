"""Verify the portable share against its SHA-256 inventory."""
import csv
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    with (ROOT / "MANIFEST_SHA256.csv").open(encoding="utf-8", newline="") as source:
        inventory = list(csv.DictReader(source))
    errors = []
    total = 0
    for row in inventory:
        path = (ROOT / row["path"]).resolve()
        if ROOT not in path.parents:
            errors.append(f"Invalid inventory path: {row['path']}")
            continue
        if not path.is_file():
            errors.append(f"Missing: {row['path']}")
            continue
        size = path.stat().st_size
        total += size
        with path.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        if size != int(row["bytes"]) or digest != row["sha256"]:
            errors.append(f"Contents differ: {row['path']}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Verified {len(inventory)} files, {total:,} bytes (excluding manifest).")


if __name__ == "__main__":
    main()
