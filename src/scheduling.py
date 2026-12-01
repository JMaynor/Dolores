"""
Stream schedule, stored in SQLite and viewed/edited entirely through /schedule.

All UI state lives in component custom IDs (e.g. "sched:day:2026-11-29"), so
buttons on existing messages keep working across bot restarts.
"""

import json
import logging
import os
import random
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import hikari
import lightbulb
from hikari.impl import MessageActionRowBuilder, ModalActionRowBuilder

from src.constants import SARCASTIC_NAMES

logger = logging.getLogger(__name__)
loader = lightbulb.Loader()

TZ = ZoneInfo("America/Chicago")
PEOPLE = ["Alex", "Jordan", "Maines", "Sam", "Tyler", "William", "Some People"]
DB_PATH = Path(
    os.environ.get(
        "SCHEDULE_DB_PATH",
        Path(__file__).resolve().parent.parent / "data" / "schedule.db",
    )
)
EDITORS = {
    int(x) for x in os.environ.get("SCHEDULE_EDITORS", "").split(",") if x.strip()
}


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------


def _connect() -> sqlite3.Connection:
    """
    Opens the schedule database, creating it and the table if needed.

    :return: An open connection with dict-like rows
    :rtype: sqlite3.Connection
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE IF NOT EXISTS streams (
            date        TEXT PRIMARY KEY,
            title       TEXT NOT NULL,
            people      TEXT NOT NULL DEFAULT '[]',
            unavailable TEXT NOT NULL DEFAULT '',
            updated_by  TEXT,
            updated_at  TEXT
        )"""
    )
    return conn


def get_streams(start: date, end: date) -> dict[date, sqlite3.Row]:
    """
    Returns the streams between two dates, inclusive.

    :param start: First day to include
    :type start: date
    :param end: Last day to include
    :type end: date
    :return: Rows keyed by their date
    :rtype: dict[date, sqlite3.Row]
    """
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT * FROM streams WHERE date BETWEEN ? AND ?",
            (start.isoformat(), end.isoformat()),
        ).fetchall()
    return {date.fromisoformat(r["date"]): r for r in rows}


def save_stream(
    day: date,
    editor: str,
    title: str | None = None,
    people: list[str] | None = None,
    unavailable: str | None = None,
) -> None:
    """
    Creates or updates a day's stream. Fields left as None are kept as-is, and
    a new row with no title gets "?" as its title.

    :param day: Day of the stream
    :type day: date
    :param editor: Name recorded as the last editor
    :type editor: str
    :param title: Stream title
    :type title: str | None
    :param people: Who is on the stream
    :type people: list[str] | None
    :param unavailable: Free-text note about who is unavailable
    :type unavailable: str | None
    """
    with closing(_connect()) as conn, conn:
        conn.execute(
            """INSERT INTO streams VALUES (
                :date, COALESCE(:title, '?'), COALESCE(:people, '[]'),
                COALESCE(:unavailable, ''), :by, :at)
            ON CONFLICT(date) DO UPDATE SET
                title = COALESCE(:title, title),
                people = COALESCE(:people, people),
                unavailable = COALESCE(:unavailable, unavailable),
                updated_by = :by, updated_at = :at""",
            {
                "date": day.isoformat(),
                "title": title,
                "people": None if people is None else json.dumps(people),
                "unavailable": unavailable,
                "by": editor,
                "at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M"),
            },
        )


def delete_stream(day: date) -> None:
    """
    Removes a day's stream.

    :param day: Day to clear
    :type day: date
    """
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM streams WHERE date = ?", (day.isoformat(),))


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------


def today() -> date:
    """
    :return: Today's date in US Central
    :rtype: date
    """
    return datetime.now(TZ).date()


def week_start(day: date) -> date:
    """
    :param day: Any day
    :type day: date
    :return: The Sunday starting that day's week
    :rtype: date
    """
    return day - timedelta(days=(day.weekday() + 1) % 7)


def short_date(day: date) -> str:
    """
    :param day: Day to format
    :type day: date
    :return: e.g. "Sun 11/29"
    :rtype: str
    """
    return f"{day:%a} {day.month}/{day.day}"


def describe(row: sqlite3.Row | None) -> str:
    """
    Formats a stream for display in an embed.

    :param row: Stream row, or None for an empty day
    :type row: sqlite3.Row | None
    :return: Markdown text, never empty
    :rtype: str
    """
    if row is None:
        return "-"
    people = ", ".join(json.loads(row["people"]))
    text = f"**{row['title']}**" + (f" ({people})" if people else "")
    if row["unavailable"]:
        text += f"\n*Unavailable:* {row['unavailable']}"
    return text


def week_view(
    start: date, editor: bool
) -> tuple[hikari.Embed, list[MessageActionRowBuilder]]:
    """
    Builds the Sun-Sat week view with navigation, plus a day picker for editors.

    :param start: Sunday of the week to show
    :type start: date
    :param editor: Whether to include edit controls
    :type editor: bool
    :return: Embed and component rows
    :rtype: tuple[hikari.Embed, list[MessageActionRowBuilder]]
    """
    days = [start + timedelta(days=i) for i in range(7)]
    streams = get_streams(days[0], days[-1])
    description = f"Week of {start:%B} {start.day}, {start.year}"
    if not streams:
        description += (
            f"\nWe ain't got shit scheduled, {random.choice(SARCASTIC_NAMES)}"
        )
    embed = hikari.Embed(title="Stream Schedule", description=description)
    for day in days:
        marker = "  ⬅ today" if day == today() else ""
        embed.add_field(
            f"{day:%A} {day.month}/{day.day}{marker}", describe(streams.get(day))
        )

    # IDs carry the shown week so prev/next/today never collide
    nav = (
        MessageActionRowBuilder()
        .add_interactive_button(
            hikari.ButtonStyle.SECONDARY, f"sched:prev:{start}", label="◀ Prev"
        )
        .add_interactive_button(
            hikari.ButtonStyle.PRIMARY, "sched:today:", label="This week"
        )
        .add_interactive_button(
            hikari.ButtonStyle.SECONDARY, f"sched:next:{start}", label="Next ▶"
        )
    )
    rows = [nav]
    if editor:
        picker_row = MessageActionRowBuilder()
        picker = picker_row.add_text_menu("sched:day:", placeholder="Edit a day...")
        for day in days:
            title = streams[day]["title"] if day in streams else "empty"
            picker.add_option(f"{short_date(day)} - {title}"[:100], day.isoformat())
        rows.append(picker_row)
    return embed, rows


def day_view(day: date) -> tuple[hikari.Embed, list[MessageActionRowBuilder]]:
    """
    Builds the edit view for a single day.

    :param day: Day being edited
    :type day: date
    :return: Embed and component rows
    :rtype: tuple[hikari.Embed, list[MessageActionRowBuilder]]
    """
    row = get_streams(day, day).get(day)
    embed = hikari.Embed(
        title=f"{day:%A} {day.month}/{day.day}/{day.year}", description=describe(row)
    )
    if row and row["updated_by"]:
        embed.set_footer(f"Last edited by {row['updated_by']} at {row['updated_at']}")

    current = json.loads(row["people"]) if row else []
    people_row = MessageActionRowBuilder()
    menu = people_row.add_text_menu(
        f"sched:people:{day}",
        placeholder="Who's on stream?",
        min_values=0,
        max_values=len(PEOPLE),
    )
    for person in PEOPLE:
        menu.add_option(person, person, is_default=person in current)

    buttons = (
        MessageActionRowBuilder()
        .add_interactive_button(
            hikari.ButtonStyle.PRIMARY,
            f"sched:edit:{day}",
            label="Edit title / unavailable",
        )
        .add_interactive_button(
            hikari.ButtonStyle.DANGER,
            f"sched:clear:{day}",
            label="Clear day",
            is_disabled=row is None,
        )
        .add_interactive_button(
            hikari.ButtonStyle.SECONDARY,
            f"sched:week:{week_start(day)}",
            label="Back to week",
        )
    )
    return embed, [people_row, buttons]


def edit_modal(day: date) -> list[ModalActionRowBuilder]:
    """
    Builds the title/unavailable form for a day, prefilled with current values.

    :param day: Day being edited
    :type day: date
    :return: Modal rows
    :rtype: list[ModalActionRowBuilder]
    """
    row = get_streams(day, day).get(day)
    return [
        ModalActionRowBuilder().add_text_input(
            "title", "Title", value=row["title"] if row else "?", max_length=200
        ),
        ModalActionRowBuilder().add_text_input(
            "unavailable",
            "Unavailable",
            style=hikari.TextInputStyle.PARAGRAPH,
            value=(row and row["unavailable"]) or hikari.UNDEFINED,
            required=False,
            max_length=500,
        ),
    ]


# ---------------------------------------------------------------------------
# Discord
# ---------------------------------------------------------------------------


@loader.command
class Schedule(
    lightbulb.SlashCommand, name="schedule", description="View the stream schedule"
):
    """
    Shows this week's streams, privately. Editors also get edit controls.
    """

    @lightbulb.invoke
    async def invoke(self, ctx: lightbulb.Context) -> None:
        """
        Function when command is invoked.

        :param ctx: Command context
        :type ctx: lightbulb.Context
        """
        embed, rows = week_view(week_start(today()), ctx.user.id in EDITORS)
        await ctx.respond(
            embed=embed, components=rows, flags=hikari.MessageFlag.EPHEMERAL
        )


@loader.listener(hikari.InteractionCreateEvent)
async def on_schedule_interaction(event: hikari.InteractionCreateEvent) -> None:
    """
    Handles every button, select, and modal submitted from a schedule message.

    :param event: The interaction event
    :type event: hikari.InteractionCreateEvent
    """
    inter = event.interaction
    if not isinstance(inter, (hikari.ComponentInteraction, hikari.ModalInteraction)):
        return
    if not inter.custom_id.startswith("sched:"):
        return
    _, action, arg = inter.custom_id.split(":", 2)
    editor = inter.user.id in EDITORS

    if action in ("week", "prev", "next", "today"):
        if action == "today":
            start = week_start(today())
        else:
            start = date.fromisoformat(arg) + timedelta(
                days={"prev": -7, "next": 7}.get(action, 0)
            )
        embed, rows = week_view(start, editor)
        await inter.create_initial_response(
            hikari.ResponseType.MESSAGE_UPDATE, embed=embed, components=rows
        )
        return

    # Everything past here writes, re-check even though messages are ephemeral
    if not editor:
        await inter.create_initial_response(
            hikari.ResponseType.MESSAGE_CREATE,
            f"You can't edit the schedule, {random.choice(SARCASTIC_NAMES)}",
            flags=hikari.MessageFlag.EPHEMERAL,
        )
        return

    who = inter.user.username
    if action == "day":
        day = date.fromisoformat(inter.values[0])
    else:
        day = date.fromisoformat(arg)

    if action == "edit":
        await inter.create_modal_response(
            f"{day:%A} {day.month}/{day.day}",
            f"sched:modal:{day}",
            components=edit_modal(day),
        )
        return
    if action == "people":
        save_stream(day, who, people=list(inter.values))
    elif action == "modal":
        fields = {
            c.custom_id: c.value for row in inter.components for c in row.components
        }
        save_stream(
            day,
            who,
            title=fields["title"].strip() or "?",
            unavailable=fields["unavailable"].strip(),
        )
    elif action == "clear":
        delete_stream(day)
    if action != "day":
        logger.info(f"{who} {action} schedule for {day}")

    embed, rows = day_view(day)
    await inter.create_initial_response(
        hikari.ResponseType.MESSAGE_UPDATE, embed=embed, components=rows
    )
