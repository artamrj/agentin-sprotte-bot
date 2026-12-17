import asyncio
from datetime import time
from pathlib import Path
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

from telegram.error import Forbidden

from bot.chats import Chats
from bot.config import Config


def test_chats_survive_restart(tmp_path):
    chats = Chats(tmp_path / "chats.json")
    chats.add(1, "Lisa")
    chats.add(2, "Frieda")
    chats.remove(2)
    assert Chats(tmp_path / "chats.json").items() == [(1, "Lisa")]


def test_broadcast_personal_text_and_drops_blocked_chats(tmp_path):
    chats = Chats(tmp_path / "chats.json")
    chats.add(1, "Lisa")
    chats.add(2, "Trude")
    bot = AsyncMock()
    bot.send_message.side_effect = [None, Forbidden("blocked")]
    asyncio.run(chats.broadcast(bot, lambda name: f"Hallo {name}"))
    assert bot.send_message.await_args_list[0].args == (1, "Hallo Lisa")
    assert chats.items() == [(1, "Lisa")]


def test_name_override():
    cfg = Config("t", None, None, Path("data"), ZoneInfo("Europe/Berlin"), time(7), None, "m")
    assert cfg.name_for("Lisa") == "Lisa"
    assert Config("t", None, "Sprotti", Path("data"), ZoneInfo("Europe/Berlin"), time(7), None, "m").name_for("Lisa") == "Sprotti"
