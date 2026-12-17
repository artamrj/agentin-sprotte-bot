"""Feature: Fuchsalarm when the Hallenbad Oberwengern is closed today.

Every day at ALARM_TIME the page is checked. Closed -> Fuchsalarm to every chat
that sent /start. Open -> silence.
Regular closing day (Monday) -> silence, that's normal.
Page not readable -> Rattenalarm, so silence always really means "open".
/check runs the same check right now and always answers.
"""

import asyncio
import logging
from html import escape
from dataclasses import dataclass
from datetime import date, datetime

import httpx
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, filters

from bot.chats import Chats
from bot.config import Config
from bot.fuchsalarm import Alarm, german_date, render, render_rattenalarm

from .ai import closed_by_notice_ai
from .check import PLACE, Page, closed_by_notice_text, fetch_html, fixed_closure, parse, regular_closed

log = logging.getLogger(__name__)
RETRY_DELAY = 120  # seconds between page fetch attempts


@dataclass(frozen=True)
class Status:
    page: Page
    regular_closed: bool
    closed_reason: str | None


async def check_day(day: date, cfg: Config, attempts: int = 1) -> Status:
    page = await _load_page(attempts)
    if regular_closed(page, day):
        return Status(page, True, None)
    reason = fixed_closure(day)
    if reason is None and page.notices:
        reason = await _check_notices(page.notices, day, cfg)
    return Status(page, False, reason)


async def _load_page(attempts: int) -> Page:
    transport = httpx.AsyncHTTPTransport(retries=2)
    async with httpx.AsyncClient(transport=transport, timeout=20) as client:
        for attempt in range(1, attempts + 1):
            try:
                return parse(await fetch_html(client))
            except Exception:
                if attempt == attempts:
                    raise
                log.warning("Seite nicht lesbar (Versuch %d), neuer Versuch in %ds", attempt, RETRY_DELAY, exc_info=True)
                await asyncio.sleep(RETRY_DELAY)
    raise RuntimeError("unreachable")


async def _check_notices(notices: list[str], day: date, cfg: Config) -> str | None:
    if cfg.openai_api_key:
        try:
            return await closed_by_notice_ai(notices, day, cfg.openai_api_key, cfg.openai_model)
        except Exception:
            log.warning("KI-Prüfung fehlgeschlagen, nutze einfache Textsuche", exc_info=True)
    notice = closed_by_notice_text(notices, day)
    return f"Hinweis auf der Webseite: „{notice}“" if notice else None


def _today(cfg: Config) -> date:
    return datetime.now(cfg.tz).date()


async def daily_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    cfg: Config = context.bot_data["config"]
    chats: Chats = context.bot_data["chats"]
    today = _today(cfg)
    try:
        status = await check_day(today, cfg, attempts=3)
    except Exception:
        log.exception("Tägliche Prüfung fehlgeschlagen")
        await chats.broadcast(context.bot, lambda name: render_rattenalarm(PLACE, cfg.name_for(name)))
        return
    log.info("Prüfung %s: %s", today, status.closed_reason or "kein Alarm")
    if status.closed_reason:
        await chats.broadcast(context.bot, lambda name: render(Alarm(PLACE, today), cfg.name_for(name)))


async def check_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cfg: Config = context.bot_data["config"]
    name = cfg.name_for(update.effective_user.first_name)
    today = _today(cfg)
    try:
        status = await check_day(today, cfg)
    except Exception:
        log.exception("Prüfung per /check fehlgeschlagen")
        text = render_rattenalarm(PLACE, name)
    else:
        if status.closed_reason:
            text = render(Alarm(PLACE, today), name)
        else:
            hours = status.page.hours[today.weekday()]
            state = "hat heute regulär zu" if status.regular_closed else "hat heute offen"
            text = f"✅ Kein Fuchsalarm! Das {PLACE.name} {state}.\n📅 {german_date(today)}\n🕒 {escape(hours)}"
            if status.page.notices:
                text += "\n\nHinweise auf der Webseite:\n" + "\n".join(f"• {escape(n)}" for n in status.page.notices)
            text += f"\n🔗 {PLACE.url}"
    await update.effective_message.reply_text(text)


def register(app: Application, cfg: Config, allowed: filters.BaseFilter) -> None:
    app.job_queue.run_daily(daily_job, time=cfg.alarm_time, name="pool-fuchsalarm")
    app.add_handler(CommandHandler("check", check_command, filters=allowed))
