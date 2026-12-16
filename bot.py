import telebot

BOT_TOKEN = "YOUR_BOT_TOKEN_HERE"

bot = telebot.TeleBot(BOT_TOKEN)

MAINTENANCE_TEXT = """THIS BOT UNDER MANTENnIGE ❌

Contact admin https://t.me/SABBIR_XYZ10

Wating for fixed..."""

@bot.message_handler(func=lambda message: True)
def maintenance_reply(message):
    bot.reply_to(message, MAINTENANCE_TEXT)

if __name__ == "__main__":
    bot.infinity_polling()
