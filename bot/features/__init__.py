"""All features of the bot. A new feature is a module with `register(app, cfg, allowed)`."""

from bot.features import pool

FEATURES = [pool]
