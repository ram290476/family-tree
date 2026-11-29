#!/usr/bin/env python3
"""Generate the family-tree site from data/*.csv into site/."""

from __future__ import annotations

import sys
from pathlib import Path

from familytree import DataError, build_site


def main() -> int:
    root = Path(__file__).resolve().parent
    try:
        graph = build_site(root / "data", root / "photos", root / "site")
    except DataError as exc:
        for line in exc.errors:
            print(line, file=sys.stderr)
        return 1
    print(f"Wrote site/ for {len(graph.people)} people.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
