"""Agentin Sprotte: start with `python -m bot`."""

import logging
from html import escape

from telegram import LinkPreviewOptions, Update
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, ContextTypes, Defaults, filters

from bot.config import Config
from bot.features import FEATURES

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cfg: Config = context.bot_data["config"]
    await update.effective_message.reply_text(
        f"Hallo {escape(cfg.owner_name)}, hier ist Agentin Sprotte 🪶\n\n"
        f"Ich gucke jeden Morgen um {cfg.alarm_time:%H:%M} Uhr, ob das Hallenbad Oberwengern zu hat. "
        "Wenn ja, gibt's Fuchsalarm 🦊. Wenn nicht, halte ich den Schnabel.\n\n"
        "/check: jetzt sofort nachgucken"
    )


def main() -> None:
    cfg = Config.from_env()
    defaults = Defaults(parse_mode=ParseMode.HTML, link_preview_options=LinkPreviewOptions(is_disabled=True))
    app = Application.builder().token(cfg.bot_token).defaults(defaults).build()
    app.bot_data["config"] = cfg

    owner = filters.User(user_id=cfg.owner_id)  # everyone else is ignored
    app.add_handler(CommandHandler("start", start, filters=owner))
    for feature in FEATURES:
        feature.register(app, cfg, owner)

    app.run_polling(allowed_updates=[Update.MESSAGE], drop_pending_updates=True)


if __name__ == "__main__":
    main()
