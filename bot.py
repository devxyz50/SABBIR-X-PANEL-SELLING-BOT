import telebot

BOT_TOKEN = "YOUR_BOT_TOKEN_HERE"
ADMIN_IDS = [8752830051]  # আপনার এডমিন আইডি

bot = telebot.TeleBot(BOT_TOKEN)

MAINTENANCE_TEXT = """THIS BOT UNDER MANTENnIGE ❌

Contact admin https://t.me/SABBIR_XYZ10

Wating for fixed..."""

@bot.message_handler(commands=['start'])
def start(message):
    if message.from_user.id in ADMIN_IDS:
        bot.reply_to(message, "✅ Admin active")
        return
    bot.reply_to(message, MAINTENANCE_TEXT)

@bot.message_handler(func=lambda m: True)
def all_msg(message):
    if message.from_user.id in ADMIN_IDS:
        return
    bot.reply_to(message, MAINTENANCE_TEXT)

if __name__ == "__main__":
    print("Maintenance bot running...")
    bot.infinity_polling()
