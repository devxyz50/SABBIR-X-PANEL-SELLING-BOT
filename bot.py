import os
import asyncio
import logging
from aiohttp import web
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
PORT = int(os.getenv("PORT", "10000"))
ADMIN_LINK = "https://t.me/SABBIR_XYZ10"

MAINTENANCE_TEXT = (
    "🚧 <b>MAINTENANCE IN PROGRESS</b> 🚧\n"
    "━━━━━━━━━━━━━━━━━━━━━━\n\n"
    "❌ <b>THIS BOT IS CURRENTLY UNDER MAINTENANCE</b>\n\n"
    "🔧 Our team is working on fixing technical issues.\n"
    "⏳ <b>Status:</b> <i>Waiting for the fix...</i>\n\n"
    "━━━━━━━━━━━━━━━━━━━━━━\n"
    "📩 <b>Need urgent help?</b>\n"
    "Tap the button below to contact the admin.\n"
    "━━━━━━━━━━━━━━━━━━━━━━\n\n"
    "🙏 <i>Thank you for your patience!</i>"
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def maintenance_keyboard():
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("👨‍💻 Contact Admin", url=ADMIN_LINK)]
        ]
    )


async def send_maintenance(message):
    await message.reply_text(
        MAINTENANCE_TEXT,
        reply_markup=maintenance_keyboard(),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


async def maintenance_msg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_message:
        await send_maintenance(update.effective_message)


async def maintenance_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer("🔧 Bot is under maintenance!", show_alert=False)
    try:
        await query.edit_message_text(
            MAINTENANCE_TEXT,
            reply_markup=maintenance_keyboard(),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
    except Exception:
        if query.message:
            await send_maintenance(query.message)


async def dummy_web_handler(request):
    return web.Response(
        text="<h2>SABBIR X STORE - Bot is under maintenance.</h2>",
        content_type="text/html",
    )


async def run_web_server():
    web_app = web.Application()
    web_app.router.add_route("*", "/{tail:.*}", dummy_web_handler)

    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logger.info(f"Web server running on port {PORT}")


async def main():
    if not BOT_TOKEN:
        logger.error("BOT_TOKEN is missing!")
        return

    app = ApplicationBuilder().token(BOT_TOKEN).build()

    # যেকোনো মেসেজ/কমান্ড/কন্টাক্টে মেইনটেন্যান্স রিপ্লাই
    app.add_handler(MessageHandler(filters.ALL, maintenance_msg))
    # পুরোনো ইনলাইন বাটন ক্লিক করলেও মেইনটেন্যান্স রিপ্লাই
    app.add_handler(CallbackQueryHandler(maintenance_cb))

    await app.initialize()

    # আগের বটের webhook মুছে দেবে, যাতে পুরোনো বট বন্ধ হয়ে নতুনটা চালু হয়
    await app.bot.delete_webhook(drop_pending_updates=True)

    await app.start()
    await app.updater.start_polling(
        drop_pending_updates=True,
        allowed_updates=Update.ALL_TYPES,
    )

    # Render Web Service-এর জন্য PORT bind
    await run_web_server()

    logger.info("✅ PREMIUM MAINTENANCE BOT STARTED!")
    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
