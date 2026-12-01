"""
One-off import of the old Notion stream schedule into the SQLite schedule DB.

Usage (from the project root, with NOTION_* vars set or in .env):
    uv run python -m src.import_notion

Safe to re-run, rows are upserted by date.
"""

import logging
import os
from datetime import date
from pathlib import Path

import httpx2
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from src.scheduling import DB_PATH, save_stream

logger = logging.getLogger(__name__)


def plain_text(prop: dict) -> str:
    """
    Flattens a Notion title or rich_text property to plain text.

    :param prop: Notion property object
    :type prop: dict
    :return: The property's text, empty if none
    :rtype: str
    """
    return "".join(part["plain_text"] for part in prop.get(prop["type"], [])).strip()


def fetch_all() -> list[dict]:
    """
    Pulls every page from the Notion data source, oldest first.

    :return: Notion page objects
    :rtype: list[dict]
    """
    url = f"{os.environ['NOTION_BASE_URL']}data_sources/{os.environ['NOTION_DATASOURCE_ID']}/query"
    headers = {
        "Authorization": f"Bearer {os.environ['NOTION_API_KEY']}",
        "Notion-Version": os.environ["NOTION_VERSION"],
    }
    body: dict = {
        "sorts": [{"property": "Date", "direction": "ascending"}],
        "page_size": 100,
    }
    pages = []
    with httpx2.Client(timeout=30, follow_redirects=True) as client:
        while True:
            response = client.post(url, headers=headers, json=body)
            response.raise_for_status()
            data = response.json()
            pages += data["results"]
            if not data.get("has_more"):
                return pages
            body["start_cursor"] = data["next_cursor"]


def main() -> None:
    """
    Imports all Notion pages into the schedule DB. Pages without a date are
    skipped, and if a date appears twice the later page wins.
    """
    logging.basicConfig(level=logging.INFO)
    seen: set[date] = set()
    for page in fetch_all():
        props = page["properties"]
        if not (props.get("Date") or {}).get("date"):
            logger.warning(f"Skipping page with no date: {page['url']}")
            continue
        day = date.fromisoformat(props["Date"]["date"]["start"][:10])
        if day in seen:
            logger.warning(
                f"Duplicate entry for {day}, keeping the later one: {page['url']}"
            )
        seen.add(day)
        save_stream(
            day,
            "notion-import",
            title=plain_text(props["Name"]) or "?",
            people=[tag["name"] for tag in props["Tags"]["multi_select"]],
            unavailable=plain_text(props["Unavailable"])
            if "Unavailable" in props
            else "",
        )
    logger.info(f"Imported {len(seen)} days into {DB_PATH}")


if __name__ == "__main__":
    main()
