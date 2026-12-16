import logging
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, filters, ContextTypes

BOT_TOKEN = "YOUR_BOT_TOKEN_HERE"  # এখানে আপনার বট টোকেন বসান
ADMIN_IDS = [8752830051]  # আপনার এডমিন আইডি

MAINTENANCE_TEXT = """THIS BOT UNDER MANTENnIGE ❌

Contact admin https://t.me/SABBIR_XYZ10

Wating for fixed..."""

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

async def maintenance_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # এডমিনরা স্বাভাবিকভাবে ব্যবহার করতে পারবেন
    if update.effective_user and update.effective_user.id in ADMIN_IDS:
        return

    if update.message:
        await update.message.reply_text(MAINTENANCE_TEXT)

def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    # যেকোনো মেসেজ বা কমান্ডে মেইনটেন্যান্স রিপ্লাই দেবে
    app.add_handler(MessageHandler(filters.ALL, maintenance_reply))

    print("Maintenance bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
