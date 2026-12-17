"""Read the free-text notices with an OpenAI model (default gpt-6-luna, fast mode).

The notices are written by hand: no year, changing wording, sometimes typos
(e.g. "Freitag, 16. Dezember" meaning the 18th). A language model handles that
far better than a regex. The answer is remembered per day and notice text, so
the model is asked at most once a day, and again only if the notices change.
"""

import logging
from datetime import date

from openai import AsyncOpenAI
from pydantic import BaseModel

from bot.config import Config
from bot.fuchsalarm import german_date

log = logging.getLogger(__name__)

# (day, notices) -> verdict. Only the latest entry is kept.
_answers: dict[tuple[date, tuple[str, ...]], str | None] = {}

INSTRUCTIONS = """\
Du liest die Hinweise auf der Webseite des Hallenbads Oberwengern.
Entscheide, ob das Hallenbad (Schwimmbad, nicht die Sauna) am genannten Tag laut
den Hinweisen für Badegäste den ganzen Tag geschlossen ist.
Geänderte oder verkürzte Öffnungszeiten bedeuten NICHT geschlossen.
Hinweise ohne Jahr gelten für das nächstliegende passende Datum.
Achte auf Tippfehler (Wochentag und Datum passen nicht zusammen) und entscheide sinnvoll.
Betreffen die Hinweise den Tag nicht, ist closed = false.
reason: ein kurzer deutscher Satz, warum geschlossen ist (leer, wenn offen)."""


class Verdict(BaseModel):
    closed: bool
    reason: str


async def closed_by_notice_ai(notices: list[str], day: date, cfg: Config) -> str | None:
    key = (day, tuple(notices))
    if key not in _answers:
        answer = await _ask(notices, day, cfg)  # errors are not remembered: next check asks again
        _answers.clear()
        _answers[key] = answer
    return _answers[key]


async def _ask(notices: list[str], day: date, cfg: Config) -> str | None:
    client = AsyncOpenAI(api_key=cfg.openai_api_key, timeout=30, max_retries=2)
    extra = {"reasoning": {"effort": cfg.openai_reasoning_effort}} if cfg.openai_reasoning_effort else {}
    response = await client.responses.parse(
        model=cfg.openai_model,
        service_tier=cfg.openai_service_tier,  # "fast" = OpenAI fast mode
        instructions=INSTRUCTIONS,
        input=f"Tag: {german_date(day)}\n\nHinweise:\n" + "\n".join(f"- {n}" for n in notices),
        text_format=Verdict,
        **extra,
    )
    log.info("KI: Modell %s, Tier %s", response.model, response.service_tier)
    verdict = response.output_parsed
    if verdict is None:
        raise ValueError("Keine Antwort vom Modell")
    return (verdict.reason or "Laut Hinweis auf der Webseite geschlossen.") if verdict.closed else None
