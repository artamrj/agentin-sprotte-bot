"""Is the Hallenbad Oberwengern closed on a given day?

Plain rules first, the free-text notices last:
  1. regular closing day from the weekly table (Monday) -> no alarm, it's normal
  2. 24.12. / 31.12. and public holidays in NRW         -> closed
  3. notices ("Hinweise") on the page                     -> closed if they say so
"""

import re
from dataclasses import dataclass
from datetime import date

import holidays
import httpx
from bs4 import BeautifulSoup, Tag

from bot.fuchsalarm import MONTHS, Place

PLACE = Place(
    name="Hallenbad Oberwengern",
    address="Hoffmann-von-Fallersleben-Str. 30, 58300 Wetter (Ruhr)",
    url="https://www.stadt-wetter.de/sport-und-freizeitbad-oberwengern/",
)

# Weekday keys as used in the page's table, Monday first.
WEEKDAY_KEYS = ["montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag"]


@dataclass(frozen=True)
class Page:
    hours: dict[int, str]  # weekday (0 = Monday) -> "07:00 Uhr – 21:00 Uhr"
    notices: list[str]


async def fetch_html(client: httpx.AsyncClient) -> str:
    response = await client.get(PLACE.url, headers={"User-Agent": "Mozilla/5.0"}, follow_redirects=True)
    response.raise_for_status()
    return response.text


def parse(html: str) -> Page:
    soup = BeautifulSoup(html, "html.parser")
    content = soup.find("main") or soup

    hours: dict[int, str] = {}
    heading = _paragraph(content, "Öffnungszeiten")  # the pool table, not "Öffnungszeiten Sauna"
    table = heading.find_next("table") if heading else None
    for row in table.find_all("tr") if table else []:
        cells = [c.get_text(" ", strip=True) for c in row.find_all("td")]
        if len(cells) == 2:
            for day, key in enumerate(WEEKDAY_KEYS):
                if cells[0].lower().startswith(key):
                    hours[day] = cells[1]
    if len(hours) != 7:
        raise ValueError("Öffnungszeiten-Tabelle nicht gefunden: Seite hat sich geändert")

    notices: list[str] = []
    heading = _paragraph(content, "Hinweise:")
    block = heading.find_next_sibling() if heading else None
    if isinstance(block, Tag) and block.name in ("ul", "ol"):
        notices = [li.get_text(" ", strip=True) for li in block.find_all("li")]
    return Page(hours=hours, notices=[n for n in notices if n])


def _paragraph(root: Tag, text: str) -> Tag | None:
    """The <p> whose whole text is exactly `text` (e.g. a bold section title)."""
    for p in root.find_all("p"):
        if p.get_text(strip=True) == text:
            return p
    return None


def regular_closed(page: Page, day: date) -> bool:
    return "geschlossen" in page.hours[day.weekday()].lower()


def fixed_closure(day: date) -> str | None:
    if (day.month, day.day) == (12, 24):
        return "Heiligabend: Bad bleibt geschlossen."
    if (day.month, day.day) == (12, 31):
        return "Silvester: Bad bleibt geschlossen."
    holiday = holidays.country_holidays("DE", subdiv="NW", years=day.year).get(day)
    return f"Feiertag ({holiday}): Bad bleibt geschlossen." if holiday else None


_DATE = re.compile(r"(\d{1,2})\.\s*(?:(\d{1,2})\.|(" + "|".join(MONTHS) + r"))", re.IGNORECASE)


def closed_by_notice_text(notices: list[str], day: date) -> str | None:
    """Simple safety net when the AI check is not available.

    Finds a date in a notice that matches `day` and checks whether the text right
    after it (up to the next date) says "geschlossen".
    """
    for notice in notices:
        matches = list(_DATE.finditer(notice))
        for i, m in enumerate(matches):
            month = int(m[2]) if m[2] else MONTHS.index(m[3].capitalize()) + 1
            if (int(m[1]), month) != (day.day, day.month):
                continue
            end = matches[i + 1].start() if i + 1 < len(matches) else len(notice)
            if "geschlossen" in notice[m.end():end].lower():
                return notice
    return None
