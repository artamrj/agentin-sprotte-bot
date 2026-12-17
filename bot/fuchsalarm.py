"""Fuchsalarm: how Sprotte tells you something important.

Every feature that needs to raise an alarm builds an `Alarm` and sends
`render(alarm, name)`: a random Sprotte text plus a link to check yourself.
"""

import random
from dataclasses import dataclass
from datetime import date
from html import escape

WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember"]


def german_date(day: date) -> str:
    return f"{WEEKDAYS[day.weekday()]}, {day.day}. {MONTHS[day.month - 1]} {day.year}"


@dataclass(frozen=True)
class Place:
    name: str
    address: str
    url: str


@dataclass(frozen=True)
class Alarm:
    place: Place
    day: date


# {name} = who gets it, {ort} = place name, {datum} = "Mittwoch, 16. Dezember 2026"
FUCHSALARM = [
    "{name}? Ich bin's, Sprotte!\n\n🦊 <b>FUCHSALARM!</b>\n\n"
    "Stell dir vor, das {ort} hat heute, am {datum}, zu!\n\n"
    "Das gibt's doch nicht!\n\n"
    "Ich sag dir Bescheid, wenn's was Neues gibt. Großes Hühnerehrenwort! 🪶",

    "{name}! <b>Fuchsalarm!</b> 🦊\n\n"
    "Das {ort} hat heute ({datum}) tatsächlich zu!\n\n"
    "Gut, dass ich noch mal nachgeguckt hab.\n\nDeine Sprotte 🪶",

    "{name}? Sprotte hier. <b>FUCHSALARM!</b> 🦊\n\n"
    "Es geht um Leben und Tod. Na ja, fast.\n\n"
    "Das {ort} hat heute ({datum}) geschlossen!\n\nSo ein Mist aber auch!",

    "Hey, {name}! Hör mal, <b>Fuchsalarm!</b> 🦊\n\n"
    "Das {ort} hat heute, am {datum}, zu. Kannst du dir das vorstellen?!\n\n"
    "Wollt dir nur schnell Bescheid sagen.\n\nBis dann! 🪶",

    "🦊 <b>FUCHSALARM!</b> Wichtige Bandensache, {name}!\n\n"
    "Das {ort} bleibt heute ({datum}) geschlossen.\n\n"
    "Badesachen können im Schrank bleiben.\n\nDein Oberhuhn Sprotte 🪶",
]

RATTENALARM = (
    "🐀 <b>Rattenalarm!</b> {name}, ich konnte heute nicht nachgucken, "
    "ob das {ort} offen hat.\n\nSprotte 🪶\n\n👉 <a href=\"{url}\">Selbst nachgucken</a>"
)


def render(alarm: Alarm, name: str) -> str:
    text = random.choice(FUCHSALARM).format(
        name=escape(name), ort=escape(alarm.place.name), datum=german_date(alarm.day)
    )
    return f'{text}\n\n👉 <a href="{alarm.place.url}">Selbst nachgucken</a>'


def render_rattenalarm(place: Place, name: str) -> str:
    return RATTENALARM.format(name=escape(name), ort=escape(place.name), url=place.url)
