# Agentin Sprotte 🪶

Private Telegram bot (`@AgentinSprotteBot`). Only the owner can use it; everyone else is ignored.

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

Commands: `/start`, `/check` (check right now, always answers).

### How the decision works

1. **Rules** (no AI): the weekly table, holidays (`holidays` library), 24.12. / 31.12.
2. **Notices** ("Hinweise") are free text with no year and sometimes typos. When there are any,
   a small OpenAI model reads them and answers `closed: yes/no + reason`.
   Without `OPENAI_API_KEY`, or if the API fails, a simple date search is used instead.

## Run

1. Create the bot with [@BotFather](https://t.me/BotFather), get your user id from [@userinfobot](https://t.me/userinfobot).
2. `cp .env.example .env` and fill it in.
3. Start it:

```bash
docker compose up -d
```

Then send `/start` to the bot once (Telegram only lets a bot write to you after that).

The image `ghcr.io/artamrj/agentin-sprotte-bot` is built and pushed by GitHub Actions on every push
(`latest` = default branch). If the package is private, run `docker login ghcr.io` on the server first.

## Develop

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q
BOT_TOKEN=... OWNER_ID=... python -m bot
```

## Structure

```
bot/
  __main__.py        start, owner-only filter, registers features
  config.py          settings from environment
  fuchsalarm.py      alarm messages (random Sprotte texts + facts)
  features/
    __init__.py      FEATURES list: add new features here
    pool/            Hallenbad Oberwengern
      __init__.py    daily job + /check
      check.py       fetch + parse page, rules
      ai.py          OpenAI notice reader
tests/               tests against a saved copy of the real page
```

A new feature is a module with `register(app, cfg, owner)`, added to `FEATURES`.
