# Agentin Sprotte 🪶

Private Telegram bot (`@AgentinSprotteBot`).

**Who can use it:** set in Telegram, BotFather → Bot Settings → *Restrict bot usage* → Allowed users.
Everyone allowed who sends `/start` gets the alarms (`/stop` to unsubscribe). Group chats are ignored.
Optional extra lock: `OWNER_ID` (one Telegram user id).

## Feature: Fuchsalarm for Hallenbad Oberwengern 🦊

Every day at **07:00** (Europe/Berlin) Sprotte checks
[stadt-wetter.de](https://www.stadt-wetter.de/sport-und-freizeitbad-oberwengern/):

| Situation | What happens |
|---|---|
| Open | Nothing |
| Regular closing day (Monday) | Nothing |
| Public holiday (NRW), 24.12., 31.12. | 🦊 Fuchsalarm |
| A notice on the page says it's closed today | 🦊 Fuchsalarm |
| Page can't be read (after 3 tries) | 🐀 Rattenalarm, check yourself |

Commands: `/start` (subscribe), `/stop` (unsubscribe), `/check` (check right now, always answers).

### How the decision works

1. **Rules** (no AI): the weekly table, holidays (`holidays` library), 24.12. / 31.12.
2. **Notices** ("Hinweise") are free text with no year and sometimes typos. When there are any,
   OpenAI `gpt-6-luna` in fast mode (`service_tier=fast`) reads them and answers `closed: yes/no + reason`.
   The answer is remembered per day and notice text: at most one AI request a day, a new one only if the notices change.
   Without `OPENAI_API_KEY`, or if the API fails, a simple date search is used instead.

## Run

1. Create the bot with [@BotFather](https://t.me/BotFather) and turn on *Restrict bot usage* for your account(s).
2. `cp .env.example .env` and fill it in.
3. Start it:

```bash
docker compose up -d
```

Then send `/start` to the bot. Who pressed `/start` is saved in the `data` volume, so it survives restarts and updates.

The image `ghcr.io/artamrj/agentin-sprotte-bot` is built and pushed by GitHub Actions on every push
(`latest` = default branch). If the package is private, run `docker login ghcr.io` on the server first.

## Develop

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q          # unit + end-to-end tests (fake Telegram and OpenAI servers)
LIVE=1 python -m pytest -q   # also checks that the real web page still parses
BOT_TOKEN=... python -m bot   # saves chats in ./data
```

## Structure

```
bot/
  __main__.py        /start, /stop, access filter, registers features
  config.py          settings from environment
  chats.py           who gets alarms (/start), saved in data/chats.json
  fuchsalarm.py      alarm messages (random Sprotte texts + link)
  features/
    __init__.py      FEATURES list: add new features here
    pool/            Hallenbad Oberwengern
      __init__.py    daily job + /check
      check.py       fetch + parse page, rules
      ai.py          OpenAI notice reader
tests/               tests against a saved copy of the real page
```

A new feature is a module with `register(app, cfg, allowed)`, added to `FEATURES`.
