from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.db import session_scope
from app.services.encar import EncarScraper
from app.services.sync import CarSyncService


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Refresh ENCAR data and store it in DB."
    )
    parser.add_argument(
        "--url",
        action="append",
        dest="urls",
        help="ENCAR detail page URL or list/search URL. Can be passed multiple times.",
    )
    parser.add_argument(
        "--limit", type=int, default=24, help="How many detail pages to process."
    )
    parser.add_argument(
        "--headful", action="store_true", help="Run browser in visible mode."
    )
    parser.add_argument(
        "--deactivate-missing",
        action="store_true",
        help="Deactivate cars that were not found in the current run.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not args.urls:
        raise SystemExit("Pass at least one --url value.")

    scraper = EncarScraper(headless=not args.headful)
    items = scraper.scrape(args.urls, limit=args.limit)

    with session_scope() as session:
        stats = CarSyncService(session).sync(
            items, deactivate_missing=args.deactivate_missing
        )

    print(f"Parsed: {len(items)}")
    print(f"Created: {stats['created']}")
    print(f"Updated: {stats['updated']}")
    print(f"Deactivated: {stats['deactivated']}")


if __name__ == "__main__":
    main()
