"""Agentin Sprotte: start with `python -m bot`."""

import logging
from html import escape

from telegram import LinkPreviewOptions, Update
from telegram.constants import ParseMode
from telegram.error import NetworkError
from telegram.ext import Application, CommandHandler, ContextTypes, Defaults, filters

from bot.chats import Chats
from bot.config import Config
from bot.features import FEATURES

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)  # would log URLs with the bot token
log = logging.getLogger("bot")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cfg: Config = context.bot_data["config"]
    chats: Chats = context.bot_data["chats"]
    name = update.effective_user.first_name
    chats.add(update.effective_chat.id, name)
    await update.effective_message.reply_text(
        f"Hallo {escape(cfg.name_for(name))}, hier ist Agentin Sprotte 🪶\n\n"
        f"Ich gucke jeden Morgen um {cfg.alarm_time:%H:%M} Uhr, ob das Hallenbad Oberwengern zu hat. "
        "Wenn ja, gibt's Fuchsalarm 🦊. Wenn nicht, halte ich den Schnabel.\n\n"
        "/check: jetzt sofort nachgucken\n"
        "/stop: keine Alarme mehr"
    )


async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.bot_data["chats"].remove(update.effective_chat.id)
    await update.effective_message.reply_text("Okay, keine Alarme mehr. Mit /start bin ich wieder da. 🪶")


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    if isinstance(context.error, NetworkError):  # short hiccup, e.g. NAS network; next request works again
        log.warning("Telegram nicht erreichbar: %s", context.error)
    else:
        log.error("Unerwarteter Fehler", exc_info=context.error)


def build_app(cfg: Config) -> Application:
    defaults = Defaults(parse_mode=ParseMode.HTML, link_preview_options=LinkPreviewOptions(is_disabled=True))
    builder = (
        Application.builder().token(cfg.bot_token).defaults(defaults)
        .connect_timeout(20).get_updates_connect_timeout(20)  # default 5s is too short for some home networks
    )
    if cfg.telegram_api_url:
        builder = builder.base_url(cfg.telegram_api_url)
    app = builder.build()
    app.bot_data["config"] = cfg
    app.bot_data["chats"] = Chats(cfg.data_dir / "chats.json")

    # Who may use the bot: set in Telegram (BotFather: Restrict bot usage).
    # Private chats only; OWNER_ID, if set, locks it to that one user as well.
    allowed = filters.ChatType.PRIVATE
    if cfg.owner_id:
        allowed &= filters.User(user_id=cfg.owner_id)

    app.add_error_handler(on_error)
    app.add_handler(CommandHandler("start", start, filters=allowed))
    app.add_handler(CommandHandler("stop", stop, filters=allowed))
    for feature in FEATURES:
        feature.register(app, cfg, allowed)
    return app


def main() -> None:
    build_app(Config.from_env()).run_polling(allowed_updates=[Update.MESSAGE], drop_pending_updates=True)


if __name__ == "__main__":
    main()
