import os
import asyncio
import logging
from aiohttp import web
from dotenv import load_dotenv
from telegram import Update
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

MAINTENANCE_TEXT = """THIS BOT UNDER MANTENnIGE ❌

Contact admin https://t.me/SABBIR_XYZ10

Wating for fixed..."""

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


async def maintenance_msg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_message:
        await update.effective_message.reply_text(MAINTENANCE_TEXT)


async def maintenance_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    try:
        await query.edit_message_text(MAINTENANCE_TEXT)
    except Exception:
        if query.message:
            await query.message.reply_text(MAINTENANCE_TEXT)


async def handle_webhook_dummy(request):
    # পুরোনো webhook বা Render health check এলে 200 OK দেবে
    return web.Response(text="MAINTENANCE BOT RUNNING")


async def run_dummy_server():
    web_app = web.Application()
    web_app.router.add_route("*", "/{tail:.*}", handle_webhook_dummy)

    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logger.info(f"Dummy web server running on port {PORT}")


async def main():
    if not BOT_TOKEN:
        logger.error("BOT_TOKEN missing!")
        return

    app = ApplicationBuilder().token(BOT_TOKEN).build()

    # সব মেসেজ / স্টার্ট / কন্টাক্ট / কমান্ডে মেইনটেন্যান্স রিপ্লাই
    app.add_handler(MessageHandler(filters.ALL, maintenance_msg))
    # সব বাটন ক্লিকেও মেইনটেন্যান্স রিপ্লাই
    app.add_handler(CallbackQueryHandler(maintenance_cb))

    await app.initialize()

    # ✅ আগের বটের webhook মুছে ফেলবে, যাতে পুরোনো বট বন্ধ হয়ে নতুনটা চলে
    await app.bot.delete_webhook(drop_pending_updates=True)

    # ✅ Polling চালু করবে
    await app.updater.start_polling(
        drop_pending_updates=True,
        allowed_updates=Update.ALL_TYPES,
    )
    await app.start()

    # ✅ Render Web Service এর PORT bind করবে
    await run_dummy_server()

    logger.info("MAINTENANCE BOT STARTED SUCCESSFULLY!")
    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
