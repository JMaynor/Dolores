"""
Self-check for the schedule storage and view helpers. Run: uv run python -m tests.test_scheduling
"""

import json
import os
import tempfile
from datetime import date
from pathlib import Path

os.environ["SCHEDULE_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "test.db")
os.environ["SCHEDULE_EDITORS"] = "123, 456"

from src import scheduling as s  # noqa: E402


def main() -> None:
    """
    Asserts week math, upsert semantics, and that views build.
    """
    assert s.EDITORS == {123, 456}
    assert s.week_start(date(2026, 12, 1)) == date(2026, 11, 29)  # Tue -> Sun
    assert s.week_start(date(2026, 11, 29)) == date(2026, 11, 29)  # Sun stays
    assert s.week_start(date(2026, 12, 5)) == date(2026, 11, 29)  # Sat -> Sun

    day = date(2026, 12, 3)
    s.save_stream(day, "a", people=["Sam"])
    row = s.get_streams(day, day)[day]
    assert row["title"] == "?" and json.loads(row["people"]) == ["Sam"]

    s.save_stream(day, "b", title="Elden Ring", unavailable="Tyler out")
    row = s.get_streams(day, day)[day]
    assert (row["title"], row["unavailable"], row["updated_by"]) == ("Elden Ring", "Tyler out", "b")
    assert json.loads(row["people"]) == ["Sam"]  # untouched field kept

    embed, rows = s.week_view(s.week_start(day), editor=True)
    assert len(embed.fields) == 7 and len(rows) == 2
    assert len(s.week_view(s.week_start(day), editor=False)[1]) == 1
    assert len(s.day_view(day)[1]) == 2 and len(s.edit_modal(day)) == 2

    s.delete_stream(day)
    assert s.get_streams(day, day) == {}
    print("ok")


if __name__ == "__main__":
    main()
