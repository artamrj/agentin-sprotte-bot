"""Settings from environment variables. Read once at start."""

import os
from dataclasses import dataclass
from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Config:
    bot_token: str
    owner_id: int | None  # optional extra lock: only this Telegram user
    owner_name: str | None  # optional: overrides the Telegram first name in messages
    data_dir: Path
    tz: ZoneInfo
    alarm_time: time
    openai_api_key: str | None
    openai_model: str
    telegram_api_url: str | None = None  # optional: own Bot API server

    def name_for(self, telegram_name: str) -> str:
        return self.owner_name or telegram_name or "du"

    @classmethod
    def from_env(cls) -> "Config":
        tz = ZoneInfo(os.getenv("TZ", "Europe/Berlin"))
        hour, minute = map(int, os.getenv("ALARM_TIME", "07:00").split(":"))
        return cls(
            bot_token=os.environ["BOT_TOKEN"],
            owner_id=int(os.environ["OWNER_ID"]) if os.getenv("OWNER_ID") else None,
            owner_name=os.getenv("OWNER_NAME") or None,
            data_dir=Path(os.getenv("DATA_DIR", "data")),
            tz=tz,
            alarm_time=time(hour, minute, tzinfo=tz),
            openai_api_key=os.getenv("OPENAI_API_KEY") or None,
            openai_model=os.getenv("OPENAI_MODEL", "gpt-5.4-mini"),
            telegram_api_url=os.getenv("TELEGRAM_API_URL") or None,
        )
