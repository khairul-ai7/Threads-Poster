"""Validate tracked repository data and workflow entrypoints without API credentials."""
from __future__ import annotations

import ast
import csv
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_DIR = ".github/workflows/"
EXPECTED_PRODUCT_COLUMNS = [
    "Item Id", "Item Name", "Offer Link", "Sales Minimum",
    "Sales Value Proxy MYR", "Commission Rate", "Price", "Review Status",
]


def tracked_files():
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True,
    )
    return {name for name in result.stdout.decode("utf-8").split("\0") if name}


def main():
    files = tracked_files()
    errors = []
    counts = {"Python": 0, "JSON": 0, "CSV": 0, "workflows": 0}
    for name in sorted(files):
        path = ROOT / name
        try:
            if name.endswith(".py"):
                ast.parse(path.read_text(encoding="utf-8"), filename=name)
                counts["Python"] += 1
            elif name.endswith(".json"):
                with path.open(encoding="utf-8") as stream:
                    data = json.load(stream)
                if not isinstance(data, (dict, list)):
                    raise ValueError("JSON state must be an object or array")
                counts["JSON"] += 1
            elif name == "products.csv":
                with path.open(encoding="utf-8-sig", newline="") as stream:
                    reader = csv.reader(stream)
                    if next(reader, None) != EXPECTED_PRODUCT_COLUMNS:
                        raise ValueError("unexpected product CSV columns")
                    for line, row in enumerate(reader, start=2):
                        if row and len(row) != len(EXPECTED_PRODUCT_COLUMNS):
                            raise ValueError(f"incorrect column count at row {line}")
                counts["CSV"] += 1
            elif name.startswith(WORKFLOW_DIR) and name.endswith((".yml", ".yaml")):
                source = path.read_text(encoding="utf-8")
                # Validate local reusable workflows and explicit script entrypoints.
                references = re.findall(r"uses:\s+\./([^\s#]+)", source)
                references += re.findall(
                    r"(?:^|\s)(?:python3?|bash)\s+((?:\./)?[\w./-]+\.(?:py|sh))(?=\s|$)",
                    source, flags=re.MULTILINE,
                )
                for ref in references:
                    if ref.removeprefix("./") not in files:
                        errors.append(f"{name}: missing tracked entrypoint {ref}")
                counts["workflows"] += 1
        except (OSError, ValueError, SyntaxError, csv.Error) as exc:
            errors.append(f"{name}: {exc}")

    print("Repository audit:", ", ".join(f"{key}={value}" for key, value in counts.items()))
    print(f"Tracked files: {len(files)}")
    if errors:
        for error in errors:
            print(f"::error::{error}")
        return 1
    print("Repository structure and data checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
