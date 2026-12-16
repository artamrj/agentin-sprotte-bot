"""Settings from environment variables. Read once at start."""

import os
from dataclasses import dataclass
from datetime import time
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Config:
    bot_token: str
    owner_id: int
    owner_name: str
    tz: ZoneInfo
    alarm_time: time
    openai_api_key: str | None
    openai_model: str

    @classmethod
    def from_env(cls) -> "Config":
        tz = ZoneInfo(os.getenv("TZ", "Europe/Berlin"))
        hour, minute = map(int, os.getenv("ALARM_TIME", "07:00").split(":"))
        return cls(
            bot_token=os.environ["BOT_TOKEN"],
            owner_id=int(os.environ["OWNER_ID"]),
            owner_name=os.getenv("OWNER_NAME", "Lisa"),
            tz=tz,
            alarm_time=time(hour, minute, tzinfo=tz),
            openai_api_key=os.getenv("OPENAI_API_KEY") or None,
            openai_model=os.getenv("OPENAI_MODEL", "gpt-5.4-mini"),
        )
