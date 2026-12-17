"""Who gets the alarms: every private chat that sent /start.

Kept in a tiny JSON file ({chat_id: first name}) so it survives restarts.
Who may use the bot at all is set in Telegram (BotFather: Restrict bot usage)
and, optionally, with OWNER_ID.
"""

import json
import logging
from collections.abc import Callable
from pathlib import Path

from telegram import Bot
from telegram.error import Forbidden

log = logging.getLogger(__name__)


class Chats:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._chats: dict[str, str] = json.loads(path.read_text()) if path.exists() else {}

    def add(self, chat_id: int, name: str) -> None:
        self._chats[str(chat_id)] = name
        self._save()

    def remove(self, chat_id: int) -> None:
        if self._chats.pop(str(chat_id), None) is not None:
            self._save()

    def items(self) -> list[tuple[int, str]]:
        return [(int(chat_id), name) for chat_id, name in self._chats.items()]

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._chats, ensure_ascii=False))
        tmp.replace(self.path)  # atomic: never a half-written file

    async def broadcast(self, bot: Bot, text_for: Callable[[str], str]) -> None:
        """Send to every chat; `text_for(name)` builds the message per person."""
        if not self._chats:
            log.warning("Niemand hat /start geschickt, Nachricht geht an niemanden")
        for chat_id, name in self.items():
            try:
                await bot.send_message(chat_id, text_for(name))
            except Forbidden:
                log.info("Chat %s hat den Bot blockiert, wird entfernt", chat_id)
                self.remove(chat_id)
            except Exception:
                log.exception("Senden an Chat %s fehlgeschlagen", chat_id)
