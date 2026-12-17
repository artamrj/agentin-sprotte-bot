"""Tests against a saved copy of the real page (December 2026)."""

import asyncio
from datetime import date, time
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from bot.config import Config
from bot.features.pool import check_day
from bot.features.pool.check import closed_by_notice_text, fixed_closure, parse, regular_closed
from bot.fuchsalarm import Alarm, german_date, render, render_rattenalarm
from bot.features.pool.check import PLACE

PAGE = parse((Path(__file__).parent / "fixtures" / "hallenbad.html").read_text(encoding="utf-8"))
CFG = Config("token", None, None, Path("data"), ZoneInfo("Europe/Berlin"), time(7), None, "model")


def run(day: date):
    async def fake_load(attempts):
        return PAGE
    with patch("bot.features.pool._load_page", fake_load):
        return asyncio.run(check_day(day, CFG))


def test_parse_weekly_table():
    assert PAGE.hours[0].startswith("geschlossen")
    assert PAGE.hours[1] == "07:00 Uhr – 21:00 Uhr (Warmbadetag)"
    assert PAGE.hours[6] == "08:00 Uhr – 15:00 Uhr"


def test_parse_notices():
    assert len(PAGE.notices) == 5
    assert "20. Dezember, ist das Hallenbad geschlossen" in PAGE.notices[0]


def test_monday_is_regular_and_silent():
    status = run(date(2026, 12, 14))
    assert status.regular_closed and status.closed_reason is None


def test_notice_closure_found_without_ai():
    assert "20. Dezember" in run(date(2026, 12, 20)).closed_reason


def test_changed_hours_are_not_closed():
    for day in (16, 17, 18, 19):
        assert run(date(2026, 12, day)).closed_reason is None


def test_fixed_closures():
    assert "Heiligabend" in fixed_closure(date(2026, 12, 24))
    assert "Silvester" in fixed_closure(date(2026, 12, 31))
    assert "Feiertag" in fixed_closure(date(2026, 12, 25))
    assert "Feiertag" in fixed_closure(date(2027, 5, 27))  # Fronleichnam, NRW only
    assert fixed_closure(date(2026, 12, 23)) is None


def test_notice_text_numeric_date():
    assert closed_by_notice_text(["Am 3.1. bleibt das Bad geschlossen"], date(2027, 1, 3))
    assert closed_by_notice_text(["Am 3.1. bleibt das Bad geschlossen"], date(2027, 1, 4)) is None
    assert closed_by_notice_text(["Am 20. Dezember geschlossen, am 21. Dezember offen"], date(2026, 12, 21)) is None


def test_messages_mention_place_date_and_link():
    text = render(Alarm(PLACE, date(2026, 12, 20)), "Lisa")
    assert "Hallenbad Oberwengern" in text and "Lisa" in text
    assert german_date(date(2026, 12, 20)) == "Sonntag, 20. Dezember 2026" and german_date(date(2026, 12, 20)) in text
    assert f'<a href="{PLACE.url}">Selbst nachgucken</a>' in text
    assert "Rattenalarm" in render_rattenalarm(PLACE, "Lisa")


def run_daily_job(day: date, tmp_path):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from bot.chats import Chats
    from bot.features.pool import daily_job

    async def fake_load(attempts):
        return PAGE
    chats = Chats(tmp_path / "chats.json")
    chats.add(1, "Lisa")
    context = SimpleNamespace(bot=AsyncMock(), bot_data={"config": CFG, "chats": chats})
    with patch("bot.features.pool._load_page", fake_load), patch("bot.features.pool._today", lambda cfg: day):
        asyncio.run(daily_job(context))
    return context.bot.send_message.await_args_list


def test_daily_job_alarms_on_closed_day(tmp_path):
    (call,) = run_daily_job(date(2026, 12, 20), tmp_path)
    assert call.args[0] == 1 and "Lisa" in call.args[1] and "fuchsalarm" in call.args[1].lower()


def test_daily_job_silent_on_open_day_and_monday(tmp_path):
    assert run_daily_job(date(2026, 12, 16), tmp_path) == []
    assert run_daily_job(date(2026, 12, 21), tmp_path) == []
