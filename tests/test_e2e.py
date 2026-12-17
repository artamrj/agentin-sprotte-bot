"""End-to-end: the real bot (handlers, filters, job queue, HTTP) against fake Telegram and OpenAI.

Only the pool web page and "today" are replaced: the page by the saved copy, today by a fixed date.
"""

import asyncio
import json
import os
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from bot.__main__ import build_app
from bot.config import Config
from tests.fakes import FakeOpenAI, FakeTelegram

BERLIN = ZoneInfo("Europe/Berlin")
HTML = (Path(__file__).parent / "fixtures" / "hallenbad.html").read_text(encoding="utf-8")
LINK = '<a href="https://www.stadt-wetter.de/sport-und-freizeitbad-oberwengern/">Selbst nachgucken</a>'

OPEN_DAY = date(2026, 12, 16)      # Wednesday, changed hours only
NOTICE_CLOSED = date(2026, 12, 20)  # Sunday, "Am Sonntag, 20. Dezember, ist das Hallenbad geschlossen"
MONDAY = date(2026, 12, 21)        # regular closing day
CHRISTMAS = date(2026, 12, 25)     # public holiday
CHRISTMAS_EVE = date(2026, 12, 24)  # Thursday, fixed closure


@pytest.fixture(autouse=True)
def _local_no_proxy(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")


@pytest.fixture(autouse=True)
def _forget_ai_answers():
    from bot.features.pool import ai
    ai._answers.clear()


@pytest.fixture
def tg():
    server = FakeTelegram()
    yield server
    server.close()


@pytest.fixture
def ai(monkeypatch):
    server = FakeOpenAI()
    monkeypatch.setenv("OPENAI_BASE_URL", server.url + "/v1")
    yield server
    server.close()


def make_cfg(tg: FakeTelegram, tmp_path: Path, **overrides) -> Config:
    values = dict(bot_token="123:TEST", owner_id=None, owner_name=None, data_dir=tmp_path, tz=BERLIN,
                  alarm_time=time(7, 0, tzinfo=BERLIN), openai_api_key=None, openai_model="gpt-6-luna",
                  telegram_api_url=tg.api_url)
    return Config(**(values | overrides))


@asynccontextmanager
async def running(cfg: Config, today: date, page: str | Exception = HTML):
    async def fake_fetch(client):
        if isinstance(page, Exception):
            raise page
        return page

    with patch("bot.features.pool.fetch_html", fake_fetch), \
         patch("bot.features.pool._today", lambda cfg: today), \
         patch("bot.features.pool.RETRY_DELAY", 0), \
         patch("bot.chats.SEND_RETRY_DELAY", 0):  # no real waiting in tests
        app = build_app(cfg)
        async with app:
            await app.start()
            await app.updater.start_polling(poll_interval=0, timeout=1, allowed_updates=["message"])
            try:
                yield app
            finally:
                await app.updater.stop()
                await app.stop()


async def until(condition, seconds: float = 10) -> None:
    for _ in range(int(seconds / 0.02)):
        if condition():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timed out")


async def say(tg: FakeTelegram, text: str, **kw) -> list[dict]:
    """Send a message to the bot, return what the bot answered."""
    before = len(tg.sent)
    update_id = tg.push(text, **kw)
    await until(lambda: tg.served_update_id >= update_id)
    await asyncio.sleep(0.3)  # time to answer (or to stay silent)
    return tg.sent[before:]


async def run_daily_job(app, tg: FakeTelegram) -> list[dict]:
    before = len(tg.sent)
    (job,) = app.job_queue.get_jobs_by_name("pool-fuchsalarm")
    await job.run(app)
    return tg.sent[before:]


def assert_fuchsalarm(msg: dict, chat_id: int, name: str, day_text: str) -> None:
    assert int(msg["chat_id"]) == chat_id
    text = msg["text"]
    assert "fuchsalarm" in text.lower() and "🦊" in text
    assert f"{name}" in text and "Hallenbad Oberwengern" in text and day_text in text
    assert text.endswith(LINK)
    assert msg["parse_mode"] == "HTML"
    assert msg["link_preview_options"]["is_disabled"] is True


# ---------------------------------------------------------------- access


def test_start_subscribes_and_groups_are_ignored(tg, tmp_path):
    async def scenario():
        async with running(make_cfg(tg, tmp_path), OPEN_DAY):
            assert await say(tg, "/start", user_id=111, chat_id=-500, chat_type="group") == []
            (reply,) = await say(tg, "/start", user_id=111, first_name="Lisa")
            assert reply["text"].startswith("Hallo Lisa, hier ist Agentin Sprotte")
            assert "07:00 Uhr" in reply["text"] and "/check" in reply["text"] and "/stop" in reply["text"]
            assert await say(tg, "hallo, wie geht's?", user_id=111) == []  # no chit-chat handler
        assert json.loads((tmp_path / "chats.json").read_text()) == {"111": "Lisa"}

    asyncio.run(scenario())


def test_owner_id_locks_out_everyone_else(tg, tmp_path):
    async def scenario():
        async with running(make_cfg(tg, tmp_path, owner_id=111), NOTICE_CLOSED):
            assert await say(tg, "/start", user_id=222, first_name="Fremder") == []
            assert await say(tg, "/check", user_id=222, first_name="Fremder") == []
            assert len(await say(tg, "/start", user_id=111)) == 1
        assert json.loads((tmp_path / "chats.json").read_text()) == {"111": "Lisa"}

    asyncio.run(scenario())


# ---------------------------------------------------------------- /check


def test_check_closed_day_gives_fuchsalarm(tg, tmp_path):
    async def scenario():
        async with running(make_cfg(tg, tmp_path), NOTICE_CLOSED):
            (reply,) = await say(tg, "/check", user_id=111, first_name="Lisa")
            assert_fuchsalarm(reply, 111, "Lisa", "Sonntag, 20. Dezember 2026")

    asyncio.run(scenario())


def test_check_open_day_and_monday(tg, tmp_path):
    async def scenario():
        async with running(make_cfg(tg, tmp_path), OPEN_DAY):
            (reply,) = await say(tg, "/check")
            assert reply["text"].startswith("✅ Kein Fuchsalarm! Das Hallenbad Oberwengern hat heute offen.")
            assert "Mittwoch, 16. Dezember 2026" in reply["text"] and "07:00 Uhr – 21:00 Uhr" in reply["text"]
            assert "Mittwoch, 16. Dezember: 07:00 bis 17:00 Uhr" in reply["text"]  # notices are shown
        async with running(make_cfg(tg, tmp_path), MONDAY):
            (reply,) = await say(tg, "/check")
            assert "hat heute regulär zu" in reply["text"] and "geschlossen (Übungsstunden der Vereine)" in reply["text"]

    asyncio.run(scenario())


def test_check_broken_page_gives_rattenalarm(tg, tmp_path):
    async def scenario():
        async with running(make_cfg(tg, tmp_path), OPEN_DAY, page="<html>neue Seite</html>"):
            (reply,) = await say(tg, "/check")
            assert "Rattenalarm" in reply["text"] and reply["text"].endswith(LINK)

    asyncio.run(scenario())


# ---------------------------------------------------------------- daily 07:00 job


def test_daily_job_is_scheduled_for_7_berlin(tg, tmp_path):
    async def scenario():
        async with running(make_cfg(tg, tmp_path), OPEN_DAY) as app:
            (job,) = app.job_queue.get_jobs_by_name("pool-fuchsalarm")
            next_run = job.next_t.astimezone(BERLIN)
            assert (next_run.hour, next_run.minute) == (7, 0)
            assert timedelta(0) < next_run - datetime.now(BERLIN) <= timedelta(days=1)

    asyncio.run(scenario())


@pytest.mark.parametrize("day, day_text", [
    (NOTICE_CLOSED, "Sonntag, 20. Dezember 2026"),
    (CHRISTMAS_EVE, "Donnerstag, 24. Dezember 2026"),
    (CHRISTMAS, "Freitag, 25. Dezember 2026"),
])
def test_daily_job_alarms_every_subscriber_by_name(tg, tmp_path, day, day_text):
    async def scenario():
        async with running(make_cfg(tg, tmp_path), day) as app:
            await say(tg, "/start", user_id=111, first_name="Lisa")
            await say(tg, "/start", user_id=222, first_name="Frieda")
            sent = sorted(await run_daily_job(app, tg), key=lambda m: int(m["chat_id"]))
            assert len(sent) == 2
            assert_fuchsalarm(sent[0], 111, "Lisa", day_text)
            assert_fuchsalarm(sent[1], 222, "Frieda", day_text)

    asyncio.run(scenario())


@pytest.mark.parametrize("day", [OPEN_DAY, date(2026, 12, 17), date(2026, 12, 18), date(2026, 12, 19), MONDAY])
def test_daily_job_silent_when_open_or_regular_monday(tg, tmp_path, day):
    async def scenario():
        async with running(make_cfg(tg, tmp_path), day) as app:
            await say(tg, "/start")
            assert await run_daily_job(app, tg) == []

    asyncio.run(scenario())


def test_daily_job_page_down_gives_rattenalarm_after_retries(tg, tmp_path):
    async def scenario():
        calls = []

        async def failing_fetch(client):
            calls.append(1)
            raise ConnectionError("down")

        async with running(make_cfg(tg, tmp_path), OPEN_DAY) as app:
            await say(tg, "/start")
            with patch("bot.features.pool.fetch_html", failing_fetch):
                (msg,) = await run_daily_job(app, tg)
            assert len(calls) == 3
            assert "Rattenalarm" in msg["text"] and "Lisa" in msg["text"]

    asyncio.run(scenario())


def test_stop_blocked_and_restart(tg, tmp_path):
    async def scenario():
        async with running(make_cfg(tg, tmp_path), NOTICE_CLOSED) as app:
            await say(tg, "/start", user_id=111, first_name="Lisa")
            await say(tg, "/start", user_id=222, first_name="Frieda")
            await say(tg, "/start", user_id=333, first_name="Trude")
            (reply,) = await say(tg, "/stop", user_id=222)
            assert "keine Alarme mehr" in reply["text"]
            tg.blocked_chats.add(333)  # Trude blocked the bot
            sent = await run_daily_job(app, tg)
            assert [int(m["chat_id"]) for m in sent] == [111]
        assert json.loads((tmp_path / "chats.json").read_text()) == {"111": "Lisa"}

        # restart: subscribers are still known
        async with running(make_cfg(tg, tmp_path), NOTICE_CLOSED) as app:
            sent = await run_daily_job(app, tg)
            assert [int(m["chat_id"]) for m in sent] == [111]

    asyncio.run(scenario())


def test_network_hiccups_do_not_lose_the_alarm_or_kill_the_bot(tg, tmp_path, caplog):
    async def scenario():
        async with running(make_cfg(tg, tmp_path), NOTICE_CLOSED) as app:
            await say(tg, "/start")
            tg.failing_sends = 1
            assert await say(tg, "/check") == []  # reply lost in the hiccup ...
            assert "Telegram nicht erreichbar" in caplog.text
            assert len(await say(tg, "/check")) == 1  # ... bot keeps working

            tg.failing_sends = 3  # alarm is retried until Telegram is back
            (msg,) = await run_daily_job(app, tg)
            assert_fuchsalarm(msg, 111, "Lisa", "Sonntag, 20. Dezember 2026")

            tg.failing_sends = 99  # Telegram down for good: given up, no crash
            assert await run_daily_job(app, tg) == []
            assert "Nachricht an 111 verloren" in caplog.text

    asyncio.run(scenario())


def test_owner_name_overrides_telegram_name(tg, tmp_path):
    async def scenario():
        async with running(make_cfg(tg, tmp_path, owner_name="Sprotti"), NOTICE_CLOSED) as app:
            await say(tg, "/start", first_name="Lisa")
            (msg,) = await run_daily_job(app, tg)
            assert "Sprotti" in msg["text"] and "Lisa" not in msg["text"]

    asyncio.run(scenario())


# ---------------------------------------------------------------- OpenAI notice check


def test_ai_reads_notices_and_decides(tg, ai, tmp_path):
    async def scenario():
        cfg = make_cfg(tg, tmp_path, openai_api_key="sk-test")
        async with running(cfg, NOTICE_CLOSED) as app:
            await say(tg, "/start")
            (msg,) = await run_daily_job(app, tg)
            assert_fuchsalarm(msg, 111, "Lisa", "Sonntag, 20. Dezember 2026")

        request = ai.requests[-1]
        assert request["path"] == "/v1/responses" and request["model"] == "gpt-6-luna"
        assert request["service_tier"] == "fast" and "reasoning" not in request
        assert "Tag: Sonntag, 20. Dezember 2026" in request["input"]
        assert "Am Sonntag, 20. Dezember, ist das Hallenbad geschlossen" in request["input"]
        assert request["text"]["format"]["type"] == "json_schema"
        assert set(request["text"]["format"]["schema"]["properties"]) == {"closed", "reason"}

        from bot.features.pool import ai as ai_module

        # optional reasoning effort is passed through
        ai_module._answers.clear()
        async with running(make_cfg(tg, tmp_path, openai_api_key="sk-test", openai_reasoning_effort="low"), NOTICE_CLOSED) as app:
            await run_daily_job(app, tg)
        assert ai.requests[-1]["reasoning"] == {"effort": "low"}

        ai.verdict = {"closed": False, "reason": ""}  # the model has the last word on notices
        ai_module._answers.clear()
        async with running(cfg, NOTICE_CLOSED) as app:
            assert await run_daily_job(app, tg) == []

    asyncio.run(scenario())


def test_ai_asked_once_per_day_and_notice_text(tg, ai, tmp_path):
    async def scenario():
        cfg = make_cfg(tg, tmp_path, openai_api_key="sk-test")
        async with running(cfg, NOTICE_CLOSED) as app:
            await say(tg, "/start")
            for _ in range(3):
                assert len(await say(tg, "/check")) == 1
            assert len(await run_daily_job(app, tg)) == 1
        assert len(ai.requests) == 1  # 3x /check + daily job, one AI request

        async with running(cfg, NOTICE_CLOSED, page=HTML.replace("Aufzug wieder nutzbar", "Aufzug defekt")):
            await say(tg, "/check")
        assert len(ai.requests) == 2  # notices changed -> asked again

        async with running(cfg, date(2026, 12, 19), page=HTML.replace("Aufzug wieder nutzbar", "Aufzug defekt")):
            await say(tg, "/check")
            await say(tg, "/check")
        assert len(ai.requests) == 3  # new day -> asked once again

    asyncio.run(scenario())


def test_ai_not_asked_without_notices_or_on_fixed_rules(tg, ai, tmp_path):
    async def scenario():
        cfg = make_cfg(tg, tmp_path, openai_api_key="sk-test")
        no_notices = HTML.replace("<strong>Hinweise:</strong>", "<strong>Anderes:</strong>")
        async with running(cfg, OPEN_DAY, page=no_notices) as app:
            await say(tg, "/start")
            assert await run_daily_job(app, tg) == []
        async with running(cfg, CHRISTMAS) as app:
            assert len(await run_daily_job(app, tg)) == 1
        async with running(cfg, MONDAY) as app:
            assert await run_daily_job(app, tg) == []
        assert ai.requests == []

    asyncio.run(scenario())


def test_ai_down_falls_back_to_text_search(tg, ai, tmp_path):
    async def scenario():
        ai.fail = True
        cfg = make_cfg(tg, tmp_path, openai_api_key="sk-test")
        async with running(cfg, NOTICE_CLOSED) as app:
            await say(tg, "/start")
            (msg,) = await run_daily_job(app, tg)
            assert_fuchsalarm(msg, 111, "Lisa", "Sonntag, 20. Dezember 2026")
        async with running(cfg, OPEN_DAY) as app:
            assert await run_daily_job(app, tg) == []
        assert len(ai.requests) >= 2  # it was tried, failures are not remembered

    asyncio.run(scenario())


# ---------------------------------------------------------------- live page (optional)


@pytest.mark.skipif(not os.getenv("LIVE"), reason="set LIVE=1 to check the real web page")
def test_live_page_still_parses():
    import httpx

    from bot.features.pool.check import fetch_html, parse

    async def scenario():
        async with httpx.AsyncClient(timeout=20) as client:
            page = parse(await fetch_html(client))
        assert len(page.hours) == 7

    asyncio.run(scenario())
