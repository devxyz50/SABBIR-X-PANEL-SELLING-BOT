import os
import json
import sqlite3
import asyncio
import random
import logging
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from aiohttp import web
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters
)
from dotenv import load_dotenv

load_dotenv()

# ==================== CONFIGURATION ====================
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = [int(x.strip()) for x in os.getenv("ADMIN_IDS", "8752830051").split(",") if x.strip()]

WEBHOOK_BASE_URL = (
    os.getenv("WEBHOOK_BASE_URL")
    or os.getenv("RENDER_EXTERNAL_URL", "")
).rstrip("/")

# Panel Shop API (Hardcoded from your docs)
PANEL_API_ENDPOINT = "https://modpanels.shop/reseller_api.php"
PANEL_API_KEY = "00572d52f7f83f1801943c48e36e57cc"

# F9Bazar Payment Gateway
F9_CREATE_URL = "https://payment.f9bazar.com/api/payment/create"
F9_VERIFY_URL = "https://payment.f9bazar.com/api/payment/verify"
F9_BRAND_KEY = os.getenv("F9_BRAND_KEY", "YOUR_BRAND_KEY")
F9_API_KEY = os.getenv("F9_API_KEY", "")
F9_SECRET_KEY = os.getenv("F9_SECRET_KEY", "")

DB_FILE = "sabbir_store.db"
BST = ZoneInfo("Asia/Dhaka")

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# Conversation states
CUSTOM_AMOUNT_STATE = 1
DEVICE_ID_STATE = 2
ADMIN_SEARCH_USER = 10
ADMIN_ADD_BAL = 11
ADMIN_DEDUCT_BAL = 12
ADMIN_BROADCAST = 13
ADMIN_EDIT_PRICE = 20
ADMIN_EDIT_R_PRICE = 21
ADMIN_SET_RESFEE = 30
ADMIN_SET_CHANNEL = 31
ADMIN_SET_DL = 32

# ==================== DATABASE ====================
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        full_name TEXT,
        phone TEXT,
        balance REAL DEFAULT 0.0,
        total_spent REAL DEFAULT 0.0,
        total_deposited REAL DEFAULT 0.0,
        ref_earned REAL DEFAULT 0.0,
        referrer_id INTEGER DEFAULT 0,
        is_reseller INTEGER DEFAULT 0,
        is_banned INTEGER DEFAULT 0,
        last_spin TEXT DEFAULT '',
        created_at TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE,
        icon TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pid INTEGER,
        name TEXT,
        category_id INTEGER,
        device_id_req INTEGER DEFAULT 0,
        active INTEGER DEFAULT 1
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS plans (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER,
        duration TEXT,
        regular_price REAL,
        reseller_price REAL,
        stock INTEGER DEFAULT 1
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        product_name TEXT,
        pid INTEGER,
        duration TEXT,
        amount REAL,
        payment_method TEXT,
        license_key TEXT,
        status TEXT DEFAULT 'COMPLETED',
        created_at TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        type TEXT,
        amount REAL,
        details TEXT,
        created_at TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        local_txid TEXT UNIQUE,
        secret_token TEXT UNIQUE,
        user_id INTEGER,
        f9_txid TEXT,
        amount REAL,
        purpose TEXT,
        purpose_data TEXT,
        status TEXT DEFAULT 'PENDING',
        created_at TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )""")
    conn.commit()

    defaults = {
        "reseller_fee": "200",
        "main_channel": "https://t.me/SabbirXOfficial",
        "download_link": "https://t.me/SabbirXOfficial",
        "bot_username": "JibonModsShopbot"
    }
    for k, v in defaults.items():
        c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

    cats = [
        ("ANDROID NON ROOT", "📱"),
        ("ANDROID ROOT", "🔓"),
        ("I PHONE IOS", "🍎"),
        ("PC DESKTOP", "💻")
    ]
    for name, icon in cats:
        c.execute("INSERT OR IGNORE INTO categories (name, icon) VALUES (?, ?)", (name, icon))
    conn.commit()

    c.execute("SELECT COUNT(*) FROM products")
    if c.fetchone()[0] == 0:
        seed_products(c)
    conn.commit()
    conn.close()

def seed_products(c):
    data = [
        (30, "AIM HACK ANDRIOD + IOS", 1, 0, [("1 Hour",11,8,1),("1 Day",75,57,1),("3 Hours",25,19,1),("3 Days",102,78,1),("6 Hours",42,32,1),("7 Days",222,170,1),("12 Hours",55,42,1),("15 Days",286,220,1)]),
        (10, "ALPHA REGEDIT EXTERNAL", 3, 0, [("1 Day",22,17,1),("1 Day",65,50,1),("3 Days",46,35,1),("7 Days",104,80,1),("30 Days",169,130,1)]),
        (7, "ANGRY MOD APK", 1, 0, [("1 Day",30,23,1),("7 Days",78,60,1),("15 Days",143,110,1),("30 Days",182,140,1)]),
        (16, "BR MODS PC", 4, 0, [("1 Day",50,38,1),("10 Days",91,70,1),("30 Days",156,120,1)]),
        (32, "BR MODS [ NON ROOT ]", 1, 0, [("1 Day",35,27,1),("10 Days",121,93,1),("30 Days",195,150,1)]),
        (15, "BR MODS [ROOT] APK", 2, 0, [("1 Day",36,28,1),("7 Days",91,70,1),("15 Days",156,120,1),("30 Days",286,220,1)]),
        (25, "CLOUD CODM iOS", 3, 0, [("7 Days",481,370,1),("30 Days",936,720,1)]),
        (36, "DELTA MOD ROOT", 2, 0, [("1 Day",55,42,1),("7 Days",124,95,1),("15 Days",247,190,1),("30 Days",345,265,1)]),
        (26, "DRIP 8BP EZTEAM", 1, 0, [("1 Day",72,55,1),("7 Days",130,100,1),("30 Days",338,260,1)]),
        (1, "DRIP CLIENT APKMOD", 1, 0, [("1 Day",18,14,1),("3 Days",35,27,1),("7 Days",78,60,1),("15 Days",124,95,1),("30 Days",169,130,1)]),
        (2, "DRIP CLIENT PROXY APK", 1, 0, [("1 Day",23,18,1),("3 Days",36,28,1),("7 Days",85,65,1),("30 Days",150,115,1)]),
        (9, "DRIP CLIENT ROOT APK", 2, 0, [("1 Day",30,23,1),("7 Days",104,80,1),("30 Days",208,160,1)]),
        (3, "DRIP WIRE APK", 1, 0, [("1 Day",39,30,1),("3 Hours",13,10,1),("6 Hours",20,15,1),("7 Days",156,120,1),("12 Hours",33,25,1),("30 Days",332,255,1)]),
        (8, "ESING CERTIFICATE", 1, 0, [("1 Years",260,200,1)]),
        (28, "FLUORITE MAGIC iOS", 3, 0, [("1 Day",273,210,1),("7 Days",546,420,1),("31 Days",1066,820,1)]),
        (34, "GUILD GLORY BOT", 4, 0, [("1 Token [4 BOT]",124,95,1),("2 Token [8 BOT]",208,160,1)]),
        (17, "HAXX-CKER PRO", 4, 0, [("5 Days",182,140,1),("10 Days",325,250,1)]),
        (13, "HEX BLADE APK", 1, 0, [("1 Day",48,37,1),("3 Days",85,65,1),("7 Days",182,140,1),("15 Days",169,130,1),("30 Days",429,330,1)]),
        (12, "HEX BLADE APKMOD/PROXY", 1, 0, [("1 Day",52,40,1),("3 Days",91,70,1),("7 Days",182,140,1),("15 Days",299,230,1),("30 Days",429,330,1)]),
        (4, "HG CHEATS APK", 1, 0, [("1 Day",39,30,1),("7 Days",72,55,1),("10 Days",130,100,1),("30 Days",156,120,1)]),
        (31, "MYTH PANEL", 1, 0, [("1 Hour",10,7.5,1),("1 Day",59,45,1),("3 Hours",18,14,1),("3 Days",107,82,1),("6 Hours",29,22,1),("7 Days",220,169,1),("12 Hours",48,37,1),("14 Days",295,227,1),("28 Days",429,330,1)]),
        (6, "PATOTEAM BLUE", 1, 0, [("3 Days",104,80,1),("7 Days",156,120,1),("15 Days",182,140,1),("30 Days",338,260,1)]),
        (11, "PATOTEAM ORENGE", 1, 0, [("3 Days",117,90,1),("7 Days",156,120,1),("15 Days",189,145,1),("30 Days",312,240,1)]),
        (18, "PATOTEAM REGEDIT PROXY", 1, 0, [("3 Days",98,75,1),("7 Days",156,120,1),("15 Days",182,140,1),("30 Days",286,220,1)]),
        (35, "PHANTOM [ANDROID+IOS]", 1, 0, [("1 Hour",13,10,1),("1 Day",61,47,1),("3 Hours",21,16,1),("3 Days",124,95,1),("6 Hours",36,28,1),("7 Days",247,190,1),("12 Hours",49,38,1),("30 Days",507,390,1)]),
        (5, "PRIME HOOK APK", 1, 0, [("1 Day",23,18,1),("3 Days",59,45,1),("7 Days",117,90,1)]),
        (22, "PUBG ZOLO ANDROID [BGMI]", 2, 0, [("1 Day",111,85,1),("7 Days",299,230,1),("30 Days",637,490,1)]),
        (14, "RAPID CORE APK", 1, 0, [("1 Day",30,23,1),("7 Days",91,70,1),("14 Days",156,120,1),("30 Days",286,220,1)]),
        (27, "REZZX MODS [NON ROOT+iOS]", 1, 0, [("1 Hour",9,7,1),("1 Day",104,80,1),("3 Hours",20,15,1),("3 Days",215,165,1),("7 Days",215,165,1),("10 Days",390,300,1),("12 Hours",61,47,1)]),
        (21, "SLIENT CHEATS PROXY", 1, 0, [("1 Day",65,50,1),("1 Hour",10,8,1),("3 Hours",17,13,1),("3 Days",85,65,1),("7 Days",130,100,1),("12 Hours",46,35,1)]),
        (199, "testwithapi", 1, 0, [("1 Hour",1.3,1,1)]),
        (33, "TITAN MOD ROOT", 2, 0, [("1 Day",29,22,1),("7 Days",101,78,1),("15 Days",199,153,1),("30 Days",371,285,1)]),
        (23, "VEXNEX IOS IPA", 3, 0, [("1 Hour",36,28,1),("30 Days",208,160,1)]),
        (19, "XREG APKMOD", 1, 0, [("1 Hour",12,9,1),("1 Day",65,50,1),("3 Hours",23,18,1),("3 Days",156,120,1),("6 Hours",33,25,1),("12 Hours",56,43,1)]),
        (24, "ZREX APK", 1, 0, [("1 Day",12,9,1),("3 Days",33,25,1),("7 Days",65,50,1)]),
        (29, "ZYRO PANEL", 1, 0, [("1 Hour",10,8,1),("3 Hours",21,16,1),("6 Hours",29,22,1),("7 Days",163,125,1)]),
        (20, "ZYTRON PRO APK", 1, 0, [("1 Day",43,33,1),("7 Days",169,130,1),("15 Days",286,220,1),("30 Days",442,340,1)]),
    ]
    for pid, name, cat_id, dev, plans in data:
        c.execute("INSERT INTO products (pid, name, category_id, device_id_req) VALUES (?, ?, ?, ?)", (pid, name, cat_id, dev))
        prod_id = c.lastrowid
        for dur, reg, res, st in plans:
            c.execute("INSERT INTO plans (product_id, duration, regular_price, reseller_price, stock) VALUES (?, ?, ?, ?, ?)",
                      (prod_id, dur, reg, res, st))

def get_setting(key, default=""):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key=?", (key,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else default

def set_setting(key, value):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

def now_bst():
    return datetime.now(BST).strftime("%d-%b-%Y %I:%M %p BST")

# ==================== PANEL API & F9BAZAR ====================
def panel_buy_key(pid, duration, device_id=""):
    try:
        payload = {
            "api_key": PANEL_API_KEY,
            "action": "buy",
            "product_id": str(pid),
            "duration": str(duration),
            "android_id": str(device_id) if device_id else ""
        }
        r = requests.post(PANEL_API_ENDPOINT, data=payload, timeout=25)
        res = r.json()
        if res and res.get("status") == "success":
            return True, res.get("msg", "KEY_GENERATED")
        return False, res.get("msg", res.get("message", "Panel Error"))
    except Exception as e:
        logger.error(f"Panel API Error: {e}")
        return False, f"Panel API Error: {e}"

def panel_check_balance():
    try:
        r = requests.post(PANEL_API_ENDPOINT, data={"api_key": PANEL_API_KEY, "action": "balance"}, timeout=15)
        return r.json()
    except Exception as e:
        return {"status": "error", "msg": str(e)}

def f9_create_payment(cus_name, cus_email, amount, local_txid, secret_token):
    headers = {"Content-Type": "application/json", "BRAND-KEY": F9_BRAND_KEY}
    if F9_API_KEY:
        headers["API-KEY"] = F9_API_KEY
    if F9_SECRET_KEY:
        headers["SECRET-KEY"] = F9_SECRET_KEY

    base = WEBHOOK_BASE_URL or "https://example.com"
    success_url = f"{base}/pay/success?token={secret_token}"
    cancel_url = f"{base}/pay/cancel?token={secret_token}"
    payload = {
        "cus_name": cus_name,
        "cus_email": cus_email,
        "amount": str(amount),
        "success_url": success_url,
        "cancel_url": cancel_url,
        "meta_data": json.dumps({"local_txid": local_txid, "token": secret_token}),
        "metadata": {"local_txid": local_txid, "token": secret_token}
    }
    try:
        r = requests.post(F9_CREATE_URL, json=payload, headers=headers, timeout=25)
        data = r.json()
        if data.get("status") is True or data.get("payment_url"):
            return True, data.get("payment_url")
        return False, data.get("message", str(data))
    except Exception as e:
        return False, str(e)

def f9_verify_payment(f9_txid):
    headers = {"Content-Type": "application/json", "BRAND-KEY": F9_BRAND_KEY}
    if F9_API_KEY:
        headers["API-KEY"] = F9_API_KEY
    if F9_SECRET_KEY:
        headers["SECRET-KEY"] = F9_SECRET_KEY
    try:
        r = requests.post(F9_VERIFY_URL, json={"transaction_id": f9_txid}, headers=headers, timeout=25)
        data = r.json()
        return data.get("status") == "COMPLETED", data
    except Exception as e:
        return False, {}

# ==================== MAIN MENU DESIGN (SINGLE MESSAGE + EXACT LAYOUT) ====================
def get_main_menu_text(first_name: str) -> str:
    display_name = (first_name or "SABBIR").upper()
    return (
        f"🏪 <b>SABBIR X  𝗢𝗙𝗙𝗜𝗖𝗜𝗔𝗟 STORE</b> 🏪\n\n"
        f"👋 Hello, <b>{display_name}</b> !\n\n"
        f"🔑 Premium digital keys, instant delivery.\n\n"
        f"— 🛍 Wide product catalog\n"
        f"— ⚡ Instant key delivery\n"
        f"— 💳 Multiple payment gateways\n"
        f"— 🎁 Referrals & spin-to-win\n"
        f"— 🛡 24/7 admin support\n\n"
        f"Tap any button below to begin."
    )

def main_menu_ikb(user_id):
    kb = [
        [InlineKeyboardButton("🛍 SHOP NOW", callback_data="shop_now")],
        [
            InlineKeyboardButton("👤 Profile", callback_data="profile_menu"),
            InlineKeyboardButton("💳 Add Balance", callback_data="add_bal_menu")
        ],
        [
            InlineKeyboardButton("🎁 Refer", callback_data="refer_menu"),
            InlineKeyboardButton("📦 My Order", callback_data="my_orders_menu")
        ],
        [InlineKeyboardButton("📥 Download File", callback_data="download_menu")],
        [
            InlineKeyboardButton("🎰 Lucky Spin", callback_data="spin_menu"),
            InlineKeyboardButton("👑 Reseller Menu", callback_data="reseller_menu")
        ],
        [InlineKeyboardButton("📢 Main Channel", callback_data="main_channel")]
    ]
    if user_id in ADMIN_IDS:
        kb.append([InlineKeyboardButton("🛠 ADMIN PANEL", callback_data="adm_home")])
    return InlineKeyboardMarkup(kb)

def back_ikb(cb_data="main_menu"):
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data=cb_data)]])

# ==================== START & VERIFY ====================
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user.id,))
    row = c.fetchone()
    if not row:
        ref_id = 0
        if context.args and context.args[0].startswith("ref_"):
            try:
                ref_id = int(context.args[0].split("ref_")[1])
            except:
                pass
        c.execute("""INSERT INTO users (user_id, username, full_name, referrer_id, created_at)
                     VALUES (?, ?, ?, ?, ?)""",
                  (user.id, user.username or "", user.full_name, ref_id, now_bst()))
        conn.commit()
    conn.close()

    u = get_user(user.id)
    if u["is_banned"]:
        await update.message.reply_text("🚫 Your account is banned.")
        return

    if not u["phone"]:
        kb = ReplyKeyboardMarkup([[KeyboardButton("📱 Share Contact to Verify", request_contact=True)]], resize_keyboard=True)
        await update.message.reply_text(
            "🔐 <b>Verification Required</b>\n\nPlease share your phone number using the button below to verify and open store menu.",
            reply_markup=kb, parse_mode="HTML"
        )
        return

    await send_main_menu(update.message, user)

async def contact_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    contact = update.message.contact
    user = update.effective_user
    if not contact or contact.user_id != user.id:
        await update.message.reply_text("⚠️ Please share your own contact.")
        return
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("UPDATE users SET phone=? WHERE user_id=?", (contact.phone_number, user.id))
    conn.commit()
    conn.close()

    u = get_user(user.id)
    if u["referrer_id"]:
        try:
            await context.bot.send_message(u["referrer_id"], "🎉 New friend joined using your referral link!")
        except:
            pass

    # Remove bottom ReplyKeyboard cleanly with zero-width space
    await update.message.reply_text("\u200b", reply_markup=ReplyKeyboardRemove())
    await send_main_menu(update.message, user)

async def send_main_menu(message, user):
    first_name = getattr(user, "first_name", None) or (user.full_name.split()[0] if getattr(user, "full_name", None) else "SABBIR")
    text = get_main_menu_text(first_name)
    await message.reply_text(
        text,
        reply_markup=main_menu_ikb(user.id),
        parse_mode="HTML"
    )

# ==================== SHOP & PRODUCTS ====================
async def show_shop_now(target, is_edit=False):
    text = (
        "🛍 <b>𝐒𝐀𝐁𝐁𝐈𝐑 𝐗 𝐎𝐅𝐅𝐈𝐂𝐈𝐀𝐋 𝐒𝐓𝐎𝐑𝐄</b>\n\n"
        "├ 🔑 Premium Digital Keys\n"
        "├ ⚡ Fast & Instant Delivery\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "🤝 <b>𝐂𝐡𝐨𝐨𝐬𝐞 𝐘𝐨𝐮𝐫 𝐂𝐚𝐭𝐞𝐠𝐨𝐫𝐲 𝐁𝐞𝐥𝐨𝐰</b> 👇"
    )
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT id, name, icon FROM categories")
    cats = c.fetchall()
    conn.close()
    kb = [[InlineKeyboardButton(f"{icon} {name}", callback_data=f"cat_{cid}")] for cid, name, icon in cats]
    kb.append([InlineKeyboardButton("🔙 Back", callback_data="main_menu")])
    if is_edit:
        await target.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    else:
        await target.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")

async def cat_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    cat_id = int(query.data.split("_")[1])
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT id, name FROM products WHERE category_id=? AND active=1 ORDER BY name", (cat_id,))
    prods = c.fetchall()
    conn.close()

    text = (
        "🎮 ━ <b>CHOOSE YOUR GAME</b> ━ 🎮\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "⭐ <b>Available Products</b>\n\n"
        "├ 💸 Premium Keys\n"
        "├ ⚡ Instant Delivery\n"
        "├ 🔒 Secure Payment\n"
        "└ 🏆 24/7 Support\n\n"
        "📦 <b>Select a product below:</b>"
    )
    kb = []
    row = []
    for pid, name in prods:
        row.append(InlineKeyboardButton(name, callback_data=f"prod_{pid}"))
        if len(row) == 2:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    kb.append([InlineKeyboardButton("🔙 Back", callback_data="shop_now")])
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")

async def prod_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    prod_id = int(query.data.split("_")[1])
    u = get_user(query.from_user.id)
    is_res = u["is_reseller"] == 1

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT pid, name, category_id, device_id_req FROM products WHERE id=?", (prod_id,))
    prod = c.fetchone()
    c.execute("SELECT id, duration, regular_price, reseller_price, stock FROM plans WHERE product_id=?", (prod_id,))
    plans = c.fetchall()
    conn.close()

    text = f"🛒 <b>{prod[1]}</b>\n\n📊 <b>STOCK & PRICING:</b>\n━━━━━━━━━━━━━━━━━━\n"
    kb = []
    for plan_id, dur, reg_p, res_p, stock in plans:
        icon = "✅" if stock == 1 else "❌"
        price = res_p if is_res else reg_p
        res_line = f"\n└ 👑 Reseller Price: ৳{res_p:.2f}" if not is_res else "\n└ 👑 Reseller Discount Applied!"
        text += f"{icon} <b>{dur}</b>\n├ 📦 Stock: {'In Stock' if stock else 'Out of Stock'}\n├ 💰 Price: ৳{price:.2f}{res_line}\n\n"
        if stock == 1:
            kb.append([InlineKeyboardButton(f"BUY {dur} (৳{price:.2f})", callback_data=f"plan_{plan_id}")])
    text += "━━━━━━━━━━━━━━━━━━\n🎯 <b>SELECT YOUR PLAN:</b>"
    kb.append([InlineKeyboardButton("🔙 Back", callback_data=f"cat_{prod[2]}")])
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")

async def plan_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    plan_id = int(query.data.split("_")[1])
    u = get_user(query.from_user.id)
    is_res = u["is_reseller"] == 1

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""SELECT pl.id, pl.duration, pl.regular_price, pl.reseller_price, pl.stock,
                        p.id, p.pid, p.name, p.device_id_req
                 FROM plans pl JOIN products p ON pl.product_id=p.id WHERE pl.id=?""", (plan_id,))
    row = c.fetchone()
    conn.close()
    if not row or row[4] != 1:
        await query.edit_message_text("❌ Out of stock!", reply_markup=back_ikb("shop_now"))
        return

    price = row[3] if is_res else row[2]
    prod_id, pid, prod_name, dev_req = row[5], row[6], row[7], row[8]
    duration = row[1]

    context.user_data["pending_plan"] = {
        "prod_id": prod_id, "pid": pid, "name": prod_name, "duration": duration,
        "price": price, "dev_req": dev_req, "device_id": ""
    }

    text = (
        f"💳 <b>SELECT PAYMENT METHOD</b>\n"
        f" ━━━━━━━━━━━━━━━━━━\n\n"
        f"🎮 <b>{prod_name}</b>\n"
        f"⏱️ Duration: <b>{duration}</b>\n"
        f"💰 Price: <b>৳{price:.2f}</b>\n"
        f"👑 Reseller: <b>{'Yes' if is_res else 'No'}</b>\n\n"
        f"💵 Your Balance: <b>৳{u['balance']:.2f}</b>\n\n"
        f"💰 <b>CHOOSE PAYMENT:</b>"
    )
    kb = [
        [InlineKeyboardButton("💰 Pay with Wallet", callback_data="paywal_now")],
        [InlineKeyboardButton("🌐 Pay Direct (F9Bazar)", callback_data="paydir_now")],
        [InlineKeyboardButton("🔙 Back", callback_data=f"prod_{prod_id}")]
    ]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")

async def pay_wallet_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    u = get_user(query.from_user.id)
    data = context.user_data.get("pending_plan")
    if not data:
        await query.edit_message_text("⚠️ Session expired. Open Shop Now again.", reply_markup=back_ikb("shop_now"))
        return

    if u["balance"] < data["price"]:
        await query.edit_message_text(
            f"❌ <b>Insufficient Balance!</b>\n\nRequired: ৳{data['price']:.2f}\nYour Balance: ৳{u['balance']:.2f}",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("💳 Add Balance", callback_data="add_bal_menu")],
                [InlineKeyboardButton("🔙 Back", callback_data="shop_now")]
            ]), parse_mode="HTML"
        )
        return

    if data["dev_req"] == 1 and not data.get("device_id"):
        context.user_data["awaiting_device"] = data
        context.user_data["await_device_mode"] = "wallet"
        context.user_data["state"] = DEVICE_ID_STATE
        await query.edit_message_text("📱 Please send your <b>Android Device ID</b>:", parse_mode="HTML")
        return

    await deliver_order_wallet(query, context, u, data, data.get("device_id", ""), is_edit=True)

async def deliver_order_wallet(target, context, u, data, device_id, is_edit=False):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance - ?, total_spent = total_spent + ? WHERE user_id=? AND balance >= ?",
              (data["price"], data["price"], u["user_id"], data["price"]))
    if c.rowcount == 0:
        conn.close()
        if is_edit: await target.edit_message_text("❌ Insufficient balance!")
        else: await target.reply_text("❌ Insufficient balance!")
        return
    conn.commit()
    conn.close()

    ok, key = await asyncio.get_event_loop().run_in_executor(None, panel_buy_key, data["pid"], data["duration"], device_id)
    if not ok:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("UPDATE users SET balance = balance + ?, total_spent = total_spent - ? WHERE user_id=?",
                  (data["price"], data["price"], u["user_id"]))
        conn.commit()
        conn.close()
        msg = f"❌ Panel Error: {key}\nBalance refunded."
        if is_edit: await target.edit_message_text(msg, reply_markup=back_ikb("shop_now"))
        else: await target.reply_text(msg, reply_markup=back_ikb("shop_now"))
        return

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""INSERT INTO orders (user_id, product_name, pid, duration, amount, payment_method, license_key, created_at)
                 VALUES (?, ?, ?, ?, ?, 'Wallet', ?, ?)""",
              (u["user_id"], data["name"], data["pid"], data["duration"], data["price"], key, now_bst()))
    c.execute("INSERT INTO transactions (user_id, type, amount, details, created_at) VALUES (?, 'Purchase', ?, ?, ?)",
              (u["user_id"], -data["price"], f"{data['name']} ({data['duration']})", now_bst()))

    if u["referrer_id"]:
        comm = round(data["price"] * 0.25, 2)
        c.execute("UPDATE users SET balance = balance + ?, ref_earned = ref_earned + ? WHERE user_id=?",
                  (comm, comm, u["referrer_id"]))
        try:
            await context.bot.send_message(u["referrer_id"], f"🎁 You earned ৳{comm:.2f} referral commission!")
        except:
            pass
    conn.commit()
    conn.close()

    msg = (
        f"✅ <b>Payment Successful!</b>\n\n"
        f"📦 Product: <b>{data['name']}</b>\n"
        f"⏱️ Duration: <b>{data['duration']}</b>\n"
        f"💰 Amount: <b>৳{data['price']:.2f}</b>\n\n"
        f"🔑 <b>YOUR KEY:</b>\n<code>{key}</code>\n\n"
        f"Thank you for purchasing!"
    )
    if is_edit:
        await target.edit_message_text(msg, reply_markup=back_ikb("shop_now"), parse_mode="HTML")
    else:
        await target.reply_text(msg, reply_markup=back_ikb("shop_now"), parse_mode="HTML")

async def pay_direct_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    u = get_user(query.from_user.id)
    data = context.user_data.get("pending_plan")
    if not data:
        await query.edit_message_text("⚠️ Session expired.", reply_markup=back_ikb("shop_now"))
        return

    if data["dev_req"] == 1 and not data.get("device_id"):
        context.user_data["awaiting_device"] = data
        context.user_data["await_device_mode"] = "direct"
        context.user_data["state"] = DEVICE_ID_STATE
        await query.edit_message_text("📱 Please send your <b>Android Device ID</b>:", parse_mode="HTML")
        return

    await create_direct_payment_msg(query, context, u, data["price"], "order", data, True)

async def create_direct_payment_msg(target, context, u, amount, purpose, purpose_data, is_edit=False):
    local_txid = "ORD_" + uuid.uuid4().hex[:10].upper()
    secret_token = uuid.uuid4().hex
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""INSERT INTO payments (local_txid, secret_token, user_id, amount, purpose, purpose_data, created_at)
                 VALUES (?, ?, ?, ?, ?, ?, ?)""",
              (local_txid, secret_token, u["user_id"], amount, purpose, json.dumps(purpose_data), now_bst()))
    conn.commit()
    conn.close()

    ok, pay_url = await asyncio.get_event_loop().run_in_executor(
        None, f9_create_payment, u["full_name"], f"{u['user_id']}@sabbirxstore.com", amount, local_txid, secret_token
    )
    if not ok:
        msg = f"❌ Payment Gateway Error: {pay_url}"
        if is_edit: await target.edit_message_text(msg, reply_markup=back_ikb("main_menu"))
        else: await target.reply_text(msg, reply_markup=back_ikb("main_menu"))
        return

    prod_title = purpose_data["name"] if purpose == "order" else f"Wallet Top-Up ৳{amount:.2f}"
    dur_line = f"├ ⏱️ Duration: {purpose_data['duration']}\n" if purpose == "order" else ""

    text = (
        f"🇧🇩 <b>PAY.F9BAZAR PAYMENT (BKASH / NAGAD / ROCKET)</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"📦 <b>Order Summary</b>\n\n"
        f"├ 🎮 Product: <b>{prod_title}</b>\n"
        f"{dur_line}"
        f"├ 💰 Amount: <b>৳{amount:.2f} BDT</b>\n"
        f"└ 🆔 Order: <code>{local_txid}</code>\n\n"
        f"📱 <b>How to Pay</b>\n\n"
        f"├ 1️⃣ Tap the button below\n"
        f"├ 2️⃣ Complete payment via F9Bazar\n"
        f"└ 3️⃣ Auto-delivery / Balance added automatically\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"├ ⏰ Pay within 10 minutes\n"
        f"└ 🪙 Auto-credit after payment\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )
    kb = [
        [InlineKeyboardButton("💳 Pay Now", url=pay_url)],
        [InlineKeyboardButton("🔙 Back", callback_data="main_menu")]
    ]
    if is_edit:
        await target.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    else:
        await target.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")

# ==================== ADD BALANCE ====================
async def show_add_balance(target, user_id, is_edit=False):
    u = get_user(user_id)
    text = (
        f"💰 <b>ADD BALANCE</b>\n\n"
        f"💵 Current Balance: <b>৳{u['balance']:.2f}</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"💳 <b>SELECT AMOUNT TO DEPOSIT:</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n\n"
        f"⚡ Payment Methods:\n"
        f"├ 🇧🇩 F9Bazar (BKash / Nagad / Rocket)\n\n"
        f"✅ Use balance for purchases!"
    )
    kb = [
        [InlineKeyboardButton("৳100", callback_data="dep_100"), InlineKeyboardButton("৳200", callback_data="dep_200")],
        [InlineKeyboardButton("৳300", callback_data="dep_300"), InlineKeyboardButton("৳400", callback_data="dep_400")],
        [InlineKeyboardButton("৳500", callback_data="dep_500")],
        [InlineKeyboardButton("✏️ CUSTOM AMOUNT", callback_data="dep_custom")],
        [InlineKeyboardButton("🔙 Back", callback_data="main_menu")]
    ]
    if is_edit:
        await target.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    else:
        await target.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")

async def dep_amount_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "dep_custom":
        context.user_data["state"] = CUSTOM_AMOUNT_STATE
        await query.edit_message_text("✏️ Please enter the amount in BDT (e.g., 150):", reply_markup=back_ikb("add_bal_menu"))
        return
    amt = float(query.data.split("_")[1])
    u = get_user(query.from_user.id)
    await create_direct_payment_msg(query, context, u, amt, "deposit", {"amount": amt}, True)

# ==================== PROFILE / ORDERS / REFER / SPIN / RESELLER ====================
async def show_profile(target, user_id, is_edit=False):
    u = get_user(user_id)
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT COUNT(*), COALESCE(SUM(amount),0) FROM orders WHERE user_id=?", (u["user_id"],))
    ord_cnt, tot_spent = c.fetchone()
    c.execute("SELECT COUNT(*) FROM users WHERE referrer_id=?", (u["user_id"],))
    ref_cnt = c.fetchone()[0]
    conn.close()
    bot_user = get_setting("bot_username", "JibonModsShopbot")
    ref_link = f"https://t.me/{bot_user}?start=ref_{u['user_id']}"
    text = (
        f"👤 ━ <b>YOUR PROFILE</b> ━ 👤\n"
        f"━━━━━━━━━━━━━━━━━━\n\n"
        f"🆔 <b>Account Information</b>\n\n"
        f"├ 🆔 User ID: <code>{u['user_id']}</code>\n"
        f"└ 👤 Name: {u['full_name']}\n\n"
        f"💰 <b>Balance Details</b>\n\n"
        f"└ 💵 Current: <b>৳{u['balance']:.2f}</b>\n\n"
        f"📊 <b>Statistics</b>\n\n"
        f"├ 📦 Total Orders: {ord_cnt}\n"
        f"├ 💸 Total Spent: ৳{tot_spent:.2f}\n"
        f"├ 💵 Total Deposited: ৳{u['total_deposited']:.2f}\n"
        f"├ 🎁 Referral Earned: ৳{u['ref_earned']:.2f}\n"
        f"└ 👥 Total Referrals: {ref_cnt}\n\n"
        f"🔗 <b>Your Referral Link</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"<code>{ref_link}</code>\n\n"
        f"👑 Share and earn 25% commission on purchases!"
    )
    kb = [
        [InlineKeyboardButton("📜 Transaction History", callback_data="tx_history")],
        [InlineKeyboardButton("🔙 Back", callback_data="main_menu")]
    ]
    if is_edit:
        await target.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    else:
        await target.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")

async def tx_history_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT type, amount, details, created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 10", (query.from_user.id,))
    rows = c.fetchall()
    conn.close()
    text = "📜 <b>TRANSACTION HISTORY (Last 10)</b>\n━━━━━━━━━━━━━━━━━━\n\n"
    if not rows:
        text += "No transactions found."
    for t, amt, det, dt in rows:
        sign = "+" if amt >= 0 else ""
        text += f"• <b>{t}</b>: {sign}৳{amt:.2f}\n  └ {det}\n  └ {dt}\n\n"
    await query.edit_message_text(text, reply_markup=back_ikb("profile_menu"), parse_mode="HTML")

async def show_my_orders(target, user_id, is_edit=False):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT id, product_name, duration, amount, payment_method, license_key, created_at FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 10", (user_id,))
    rows = c.fetchall()
    conn.close()
    text = f"📦 <b>MY ORDERS</b>\n\n✅ <b>COMPLETED ORDERS ({len(rows)})</b>\n━━━━━━━━━━━━━━━━━━\n\n"
    if not rows:
        text += "No orders yet."
    for i, (oid, pname, dur, amt, pm, key, dt) in enumerate(rows, 1):
        text += (
            f"🛒 <b>ORDER #{i}</b>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"🎮 Product: {pname}\n"
            f"⏱️ Duration: {dur}\n"
            f"💰 Paid: ৳{amt:.2f} ({pm})\n"
            f"📅 Date: {dt}\n\n"
            f"🔑 <b>LICENSE KEY:</b>\n<code>{key}</code>\n\n"
        )
    text += "━━━━━━━━━━━━━━━━━━\n✨ Keep your keys safe!\n💎 Thank you for choosing us!"
    if is_edit:
        await target.edit_message_text(text, reply_markup=back_ikb("main_menu"), parse_mode="HTML")
    else:
        await target.reply_text(text, reply_markup=back_ikb("main_menu"), parse_mode="HTML")

async def show_refer(target, user_id, is_edit=False):
    u = get_user(user_id)
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users WHERE referrer_id=?", (u["user_id"],))
    tot_ref = c.fetchone()[0]
    c.execute("""SELECT COUNT(DISTINCT o.user_id) FROM orders o JOIN users us ON o.user_id=us.user_id WHERE us.referrer_id=?""", (u["user_id"],))
    active_ref = c.fetchone()[0]
    conn.close()
    bot_user = get_setting("bot_username", "JibonModsShopbot")
    ref_link = f"https://t.me/{bot_user}?start=ref_{u['user_id']}"
    text = (
        f"🎁 <b>REFERRAL PROGRAM</b>\n\n\n"
        f"✅ Status: ACTIVE\n"
        f"💰 Earn 25% commission on purchases! 👑 VIP Rate!\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"📊 <b>YOUR STATS:</b>\n"
        f"├ 👥 Total Referrals: {tot_ref}\n"
        f"├ 🛒 Active (Purchased): {active_ref}\n"
        f"├ 💵 Total Earned: ৳{u['ref_earned']:.2f}\n"
        f"└ 💰 Available: ৳{u['ref_earned']:.2f}\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🔗 <b>Your Referral Link:</b>\n<code>{ref_link}</code>\n\n"
        f"📱 <b>How it works:</b>\n"
        f"1. Share your link\n"
        f"2. Friend joins using your link\n"
        f"3. When they purchase, you earn 25%!\n"
        f"4. Exchange to balance or withdraw!\n\n"
        f"💡 Example: Friend buys ৳100 → You get ৳25"
    )
    kb = [
        [InlineKeyboardButton("👥 My Referral List", callback_data="ref_list")],
        [InlineKeyboardButton("🔙 Back", callback_data="main_menu")]
    ]
    if is_edit:
        await target.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    else:
        await target.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")

async def ref_list_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT user_id, full_name, created_at FROM users WHERE referrer_id=? ORDER BY user_id DESC LIMIT 20", (query.from_user.id,))
    rows = c.fetchall()
    conn.close()
    text = "👥 <b>MY REFERRAL LIST</b>\n━━━━━━━━━━━━━━━━━━\n\n"
    if not rows:
        text += "No referrals yet."
    for uid, name, dt in rows:
        text += f"• {name} (<code>{uid}</code>) - {dt}\n"
    await query.edit_message_text(text, reply_markup=back_ikb("refer_menu"), parse_mode="HTML")

async def show_download(target, is_edit=False):
    link = get_setting("download_link", "https://t.me/SabbirXOfficial")
    text = "📥 <b>DOWNLOAD FILE</b>\n\nTap the button below to download directly:"
    kb = [
        [InlineKeyboardButton("📥 Download Now", url=link)],
        [InlineKeyboardButton("🔙 Back", callback_data="main_menu")]
    ]
    if is_edit:
        await target.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    else:
        await target.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")

async def show_main_channel(target, is_edit=False):
    link = get_setting("main_channel", "https://t.me/SabbirXOfficial")
    text = "📢 <b>OUR OFFICIAL MAIN CHANNEL</b>\n\nJoin for updates, free keys & support:"
    kb = [
        [InlineKeyboardButton("📢 Join Main Channel", url=link)],
        [InlineKeyboardButton("🔙 Back", callback_data="main_menu")]
    ]
    if is_edit:
        await target.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    else:
        await target.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")

async def show_spin(target, is_edit=False):
    text = (
        "🎰 <b>LUCKY SPIN</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "🎡 Spin the wheel for rewards!\n\n"
        "🎁 <b>Possible Prizes:</b>\n"
        "├ 💰 Free balance (৳1 - ৳7)\n"
        "├ 🎟️ Discount coupon\n"
        "└ 😅 Better luck tomorrow\n\n"
        "⏰ <b>1 free spin per day!</b>\n\n"
        "━━━━━━━━━━━━━━━━━━"
    )
    kb = [
        [InlineKeyboardButton("🎰 SPIN NOW", callback_data="do_spin")],
        [InlineKeyboardButton("🔙 Back", callback_data="main_menu")]
    ]
    if is_edit:
        await target.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    else:
        await target.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")

async def do_spin_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    u = get_user(query.from_user.id)
    today = datetime.now(BST).strftime("%Y-%m-%d")
    if u["last_spin"] == today:
        await query.edit_message_text("⏰ You already used your free spin today!\nCome back tomorrow.", reply_markup=back_ikb("spin_menu"))
        return

    msg = await query.edit_message_text("⚡ Spinning... 🎰", parse_mode="HTML")
    await asyncio.sleep(1.0)
    await msg.edit_text("🎡 ⚡ 🎁 🎰 ⚡ 🎉", parse_mode="HTML")
    await asyncio.sleep(1.0)

    r = random.random()
    if r < 0.70:
        prize = round(random.uniform(1, 4), 2)
    elif r < 0.90:
        prize = round(random.uniform(4, 6), 2)
    else:
        prize = round(random.uniform(6, 7), 2)

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance + ?, last_spin=? WHERE user_id=?", (prize, today, u["user_id"]))
    c.execute("INSERT INTO transactions (user_id, type, amount, details, created_at) VALUES (?, 'Spin Win', ?, 'Lucky Spin', ?)",
              (u["user_id"], prize, now_bst()))
    conn.commit()
    conn.close()

    res_text = (
        f"🎰 <b>SPIN RESULT</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n\n"
        f"🎉🎉🎉\n\n"
        f"💰 <b>YOU WON ৳{prize:.2f}!</b>\n\n"
        f"৳{prize:.2f} has been added to your wallet balance!\n"
        f"Use it on your next purchase!\n\n"
        f"🎉🎉🎉\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🕐 Next spin available: Tomorrow"
    )
    await msg.edit_text(res_text, reply_markup=back_ikb("main_menu"), parse_mode="HTML")

async def show_reseller(target, user_id, is_edit=False):
    u = get_user(user_id)
    fee = float(get_setting("reseller_fee", "200"))
    if u["is_reseller"]:
        text = "👑 <b>RESELLER MENU</b>\n━━━━━━━━━━━━━━━━━━\n\n✅ <b>Status: ACTIVE RESELLER</b>\n\nYou get discounted Reseller Prices automatically!"
        kb = [[InlineKeyboardButton("🛍 Go to Shop", callback_data="shop_now")], [InlineKeyboardButton("🔙 Back", callback_data="main_menu")]]
    else:
        text = (
            "👑 <b>RESELLER MENU</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"💰 Reseller Membership Fee: <b>৳{fee:.2f}</b>\n\n"
            f"💵 Your Balance: ৳{u['balance']:.2f}"
        )
        kb = [
            [InlineKeyboardButton(f"👑 Buy Reseller (৳{fee:.2f})", callback_data="buy_reseller")],
            [InlineKeyboardButton("🔙 Back", callback_data="main_menu")]
        ]
    if is_edit:
        await target.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    else:
        await target.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")

async def buy_reseller_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    u = get_user(query.from_user.id)
    fee = float(get_setting("reseller_fee", "200"))
    if u["balance"] < fee:
        await query.edit_message_text(f"❌ Insufficient balance! Need ৳{fee:.2f}.", reply_markup=back_ikb("reseller_menu"))
        return
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance - ?, is_reseller = 1 WHERE user_id=?", (fee, u["user_id"]))
    c.execute("INSERT INTO transactions (user_id, type, amount, details, created_at) VALUES (?, 'Reseller', ?, 'Reseller Membership', ?)",
              (u["user_id"], -fee, now_bst()))
    conn.commit()
    conn.close()
    await query.edit_message_text("🎉 <b>You are now an Official Reseller!</b>\nAll prices are now discounted!", reply_markup=back_ikb("main_menu"), parse_mode="HTML")

# ==================== CALLBACK ROUTER ====================
async def cb_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data
    context.user_data["state"] = None

    if data == "main_menu":
        await query.answer()
        first_name = getattr(query.from_user, "first_name", None) or "SABBIR"
        text = get_main_menu_text(first_name)
        kb = main_menu_ikb(query.from_user.id)
        try:
            await query.edit_message_text(text, reply_markup=kb, parse_mode="HTML")
        except Exception:
            await query.message.delete()
            await query.message.reply_text(text, reply_markup=kb, parse_mode="HTML")
    elif data == "shop_now":
        await query.answer()
        await show_shop_now(query, True)
    elif data.startswith("cat_"):
        await cat_callback(update, context)
    elif data.startswith("prod_"):
        await prod_callback(update, context)
    elif data.startswith("plan_"):
        await plan_callback(update, context)
    elif data == "paywal_now":
        await pay_wallet_callback(update, context)
    elif data == "paydir_now":
        await pay_direct_callback(update, context)
    elif data == "add_bal_menu":
        await query.answer()
        await show_add_balance(query, query.from_user.id, True)
    elif data.startswith("dep_"):
        await dep_amount_cb(update, context)
    elif data == "profile_menu":
        await query.answer()
        await show_profile(query, query.from_user.id, True)
    elif data == "tx_history":
        await tx_history_cb(update, context)
    elif data == "my_orders_menu":
        await query.answer()
        await show_my_orders(query, query.from_user.id, True)
    elif data == "refer_menu":
        await query.answer()
        await show_refer(query, query.from_user.id, True)
    elif data == "ref_list":
        await ref_list_cb(update, context)
    elif data == "download_menu":
        await query.answer()
        await show_download(query, True)
    elif data == "main_channel":
        await query.answer()
        await show_main_channel(query, True)
    elif data == "spin_menu":
        await query.answer()
        await show_spin(query, True)
    elif data == "do_spin":
        await do_spin_cb(update, context)
    elif data == "reseller_menu":
        await query.answer()
        await show_reseller(query, query.from_user.id, True)
    elif data == "buy_reseller":
        await buy_reseller_cb(update, context)
    elif data.startswith("adm_"):
        await admin_callback(update, context)

# ==================== TEXT ROUTER ====================
async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    state = context.user_data.get("state")

    if state == CUSTOM_AMOUNT_STATE:
        try:
            amt = float(text.strip())
            if amt < 10:
                await update.message.reply_text("⚠️ Minimum deposit is ৳10. Enter again:")
                return
            u = get_user(update.effective_user.id)
            context.user_data["state"] = None
            await create_direct_payment_msg(update.message, context, u, amt, "deposit", {"amount": amt}, False)
        except:
            await update.message.reply_text("⚠️ Invalid amount. Send a number (e.g., 150):")
        return

    if state == DEVICE_ID_STATE:
        data = context.user_data.get("awaiting_device")
        mode = context.user_data.get("await_device_mode", "wallet")
        u = get_user(update.effective_user.id)
        context.user_data["state"] = None
        context.user_data["await_device_mode"] = None
        if data:
            data["device_id"] = text.strip()
            context.user_data["pending_plan"] = data
            if mode == "direct":
                await create_direct_payment_msg(update.message, context, u, data["price"], "order", data, False)
            else:
                await deliver_order_wallet(update.message, context, u, data, text.strip(), is_edit=False)
        return

    if state and state >= 10 and update.effective_user.id in ADMIN_IDS:
        await admin_text_input(update, context, state)
        return

    u = get_user(update.effective_user.id)
    if not u or not u["phone"]:
        await start_cmd(update, context)
    else:
        await send_main_menu(update.message, update.effective_user)

# ==================== ADMIN PANEL ====================
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        return
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT COUNT(*), COALESCE(SUM(balance),0) FROM users")
    u_cnt, tot_bal = c.fetchone()
    c.execute("SELECT COUNT(*), COALESCE(SUM(amount),0) FROM orders")
    o_cnt, tot_sales = c.fetchone()
    conn.close()
    pbal = await asyncio.get_event_loop().run_in_executor(None, panel_check_balance)
    pbal_txt = f"৳{pbal.get('balance', 'N/A')}" if pbal.get("status") in ["success", True] else str(pbal.get("msg", "Error"))[:25]

    text = (
        f"🛠 <b>ADMIN CONTROL PANEL</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n\n"
        f"👥 Total Users: <b>{u_cnt}</b>\n"
        f"💰 Total User Balance: <b>৳{tot_bal:.2f}</b>\n"
        f"📦 Total Orders: <b>{o_cnt}</b>\n"
        f"💵 Total Sales: <b>৳{tot_sales:.2f}</b>\n"
        f"🔑 Panel Balance: <b>{pbal_txt}</b>\n\n"
        f"Select an option:"
    )
    kb = [
        [InlineKeyboardButton("👥 User Manage", callback_data="adm_users_0"), InlineKeyboardButton("📦 Product Manage", callback_data="adm_prods_1")],
        [InlineKeyboardButton("💰 Reseller Fee", callback_data="adm_set_resfee"), InlineKeyboardButton("📢 Main Channel", callback_data="adm_set_channel")],
        [InlineKeyboardButton("📥 Download Link", callback_data="adm_set_dl"), InlineKeyboardButton("📣 Broadcast", callback_data="adm_broadcast")],
        [InlineKeyboardButton("💾 Backup DB Now", callback_data="adm_backup")],
        [InlineKeyboardButton("🔙 Main Menu", callback_data="main_menu")]
    ]
    if update.message:
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    else:
        await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "adm_home":
        await admin_panel(update, context)
    elif data.startswith("adm_users_"):
        page = int(data.split("_")[-1])
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT user_id, full_name, balance, is_reseller, is_banned FROM users ORDER BY user_id DESC LIMIT 20 OFFSET ?", (page*20,))
        rows = c.fetchall()
        conn.close()
        kb = [[InlineKeyboardButton(f"{'🚫' if ban else ('👑' if res else '👤')} {name[:14]} | ৳{bal:.1f} | {uid}", callback_data=f"adm_u_{uid}")] for uid, name, bal, res, ban in rows]
        kb.append([InlineKeyboardButton("🔍 Search User", callback_data="adm_search_user")])
        kb.append([InlineKeyboardButton("🔙 Admin Menu", callback_data="adm_home")])
        await query.edit_message_text("👥 <b>USER MANAGEMENT</b>\nSelect user or search:", reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    elif data == "adm_search_user":
        context.user_data["state"] = ADMIN_SEARCH_USER
        await query.edit_message_text("🔍 Send User ID or Username to search:", reply_markup=back_ikb("adm_users_0"))
    elif data.startswith("adm_u_"):
        uid = int(data.split("_")[2])
        u = get_user(uid)
        if not u: return
        text = (
            f"👤 <b>USER DETAILS</b>\n━━━━━━━━━━━━━━━━━━\n"
            f"🆔 ID: <code>{u['user_id']}</code>\n"
            f"👤 Name: {u['full_name']}\n"
            f"📱 Phone: {u['phone']}\n"
            f"💰 Balance: <b>৳{u['balance']:.2f}</b>\n"
            f"💸 Spent: ৳{u['total_spent']:.2f}\n"
            f"💵 Deposited: ৳{u['total_deposited']:.2f}\n"
            f"👑 Reseller: {'Yes' if u['is_reseller'] else 'No'}\n"
            f"🚫 Banned: {'Yes' if u['is_banned'] else 'No'}"
        )
        kb = [
            [InlineKeyboardButton("➕ Add Balance", callback_data=f"adm_addb_{uid}"), InlineKeyboardButton("➖ Deduct", callback_data=f"adm_dedb_{uid}")],
            [InlineKeyboardButton("🚫 Ban/Unban", callback_data=f"adm_ban_{uid}"), InlineKeyboardButton("👑 Toggle Reseller", callback_data=f"adm_res_{uid}")],
            [InlineKeyboardButton("🔙 Back", callback_data="adm_users_0")]
        ]
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    elif data.startswith("adm_addb_"):
        uid = int(data.split("_")[2])
        context.user_data["adm_target"] = uid
        context.user_data["state"] = ADMIN_ADD_BAL
        await query.edit_message_text(f"➕ Send amount to ADD for user <code>{uid}</code>:", reply_markup=back_ikb(f"adm_u_{uid}"), parse_mode="HTML")
    elif data.startswith("adm_dedb_"):
        uid = int(data.split("_")[2])
        context.user_data["adm_target"] = uid
        context.user_data["state"] = ADMIN_DEDUCT_BAL
        await query.edit_message_text(f"➖ Send amount to DEDUCT from user <code>{uid}</code>:", reply_markup=back_ikb(f"adm_u_{uid}"), parse_mode="HTML")
    elif data.startswith("adm_ban_"):
        uid = int(data.split("_")[2])
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("UPDATE users SET is_banned = 1 - is_banned WHERE user_id=?", (uid,))
        conn.commit()
        conn.close()
        await query.edit_message_text("✅ Ban status toggled.", reply_markup=back_ikb(f"adm_u_{uid}"))
    elif data.startswith("adm_res_"):
        uid = int(data.split("_")[2])
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("UPDATE users SET is_reseller = 1 - is_reseller WHERE user_id=?", (uid,))
        conn.commit()
        conn.close()
        await query.edit_message_text("✅ Reseller status toggled.", reply_markup=back_ikb(f"adm_u_{uid}"))
    elif data.startswith("adm_prods_"):
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT id, pid, name FROM products ORDER BY id LIMIT 30")
        rows = c.fetchall()
        conn.close()
        kb = [[InlineKeyboardButton(f"{pid} | {name[:22]}", callback_data=f"adm_p_{id}")] for id, pid, name in rows]
        kb.append([InlineKeyboardButton("🔙 Admin Menu", callback_data="adm_home")])
        await query.edit_message_text("📦 <b>PRODUCT MANAGEMENT</b>", reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    elif data.startswith("adm_p_"):
        id_ = int(data.split("_")[2])
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT pid, name FROM products WHERE id=?", (id_,))
        prod = c.fetchone()
        c.execute("SELECT id, duration, regular_price, reseller_price, stock FROM plans WHERE product_id=?", (id_,))
        plans = c.fetchall()
        conn.close()
        kb = [[InlineKeyboardButton(f"{dur}: ৳{reg}/{res} {'✅' if st else '❌'}", callback_data=f"adm_pl_{plid}")] for plid, dur, reg, res, st in plans]
        kb.append([InlineKeyboardButton("🔙 Back", callback_data="adm_prods_1")])
        await query.edit_message_text(f"📦 <b>{prod[1]}</b> (PID {prod[0]})", reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    elif data.startswith("adm_pl_"):
        plid = int(data.split("_")[2])
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT id, duration, regular_price, reseller_price, stock FROM plans WHERE id=?", (plid,))
        pl = c.fetchone()
        conn.close()
        kb = [
            [InlineKeyboardButton("💰 Edit Regular Price", callback_data=f"adm_edreg_{plid}")],
            [InlineKeyboardButton("👑 Edit Reseller Price", callback_data=f"adm_edres_{plid}")],
            [InlineKeyboardButton("📦 Toggle Stock", callback_data=f"adm_togst_{plid}")],
            [InlineKeyboardButton("🔙 Back", callback_data=f"adm_p_{pl[0]}")]
        ]
        await query.edit_message_text(f"⚙️ <b>{pl[1]}</b>\nRegular: ৳{pl[2]}\nReseller: ৳{pl[3]}", reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML")
    elif data.startswith("adm_edreg_"):
        plid = int(data.split("_")[2])
        context.user_data["adm_plan_id"] = plid
        context.user_data["state"] = ADMIN_EDIT_PRICE
        await query.edit_message_text("💰 Send new Regular Price (BDT):")
    elif data.startswith("adm_edres_"):
        plid = int(data.split("_")[2])
        context.user_data["adm_plan_id"] = plid
        context.user_data["state"] = ADMIN_EDIT_R_PRICE
        await query.edit_message_text("👑 Send new Reseller Price (BDT):")
    elif data.startswith("adm_togst_"):
        plid = int(data.split("_")[2])
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("UPDATE plans SET stock = 1 - stock WHERE id=?", (plid,))
        conn.commit()
        conn.close()
        await query.edit_message_text("✅ Stock status toggled!", reply_markup=back_ikb(f"adm_pl_{plid}"))
    elif data == "adm_set_resfee":
        context.user_data["state"] = ADMIN_SET_RESFEE
        await query.edit_message_text("💰 Send new Reseller Fee in BDT:")
    elif data == "adm_set_channel":
        context.user_data["state"] = ADMIN_SET_CHANNEL
        await query.edit_message_text("📢 Send new Main Channel Link:")
    elif data == "adm_set_dl":
        context.user_data["state"] = ADMIN_SET_DL
        await query.edit_message_text("📥 Send new Download Link:")
    elif data == "adm_broadcast":
        context.user_data["state"] = ADMIN_BROADCAST
        await query.edit_message_text("📣 Send message to broadcast:")
    elif data == "adm_backup":
        await send_db_backup(context.bot)
        await query.edit_message_text("✅ Database Backup Sent!", reply_markup=back_ikb("adm_home"))

async def admin_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE, state: int):
    text = update.message.text.strip()
    context.user_data["state"] = None
    if state == ADMIN_SEARCH_USER:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        if text.isdigit():
            c.execute("SELECT user_id FROM users WHERE user_id=?", (int(text),))
        else:
            c.execute("SELECT user_id FROM users WHERE username LIKE ? OR full_name LIKE ?", (f"%{text}%", f"%{text}%"))
        row = c.fetchone()
        conn.close()
        if row:
            u = get_user(row[0])
            await update.message.reply_text(f"Found: {u['full_name']} (<code>{u['user_id']}</code>) | Balance ৳{u['balance']:.2f}", parse_mode="HTML")
        else:
            await update.message.reply_text("❌ Not found.")
    elif state in [ADMIN_ADD_BAL, ADMIN_DEDUCT_BAL]:
        uid = context.user_data.get("adm_target")
        try:
            amt = float(text) * (1 if state == ADMIN_ADD_BAL else -1)
            conn = sqlite3.connect(DB_FILE)
            c = conn.cursor()
            c.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amt, uid))
            conn.commit()
            conn.close()
            await update.message.reply_text(f"✅ Updated ৳{amt:.2f} for {uid}")
        except:
            await update.message.reply_text("❌ Invalid number.")
    elif state == ADMIN_EDIT_PRICE:
        try:
            plid = context.user_data["adm_plan_id"]
            conn = sqlite3.connect(DB_FILE)
            c = conn.cursor()
            c.execute("UPDATE plans SET regular_price=? WHERE id=?", (float(text), plid))
            conn.commit()
            conn.close()
            await update.message.reply_text(f"✅ Regular price updated to ৳{text}")
        except:
            await update.message.reply_text("❌ Invalid number.")
    elif state == ADMIN_EDIT_R_PRICE:
        try:
            plid = context.user_data["adm_plan_id"]
            conn = sqlite3.connect(DB_FILE)
            c = conn.cursor()
            c.execute("UPDATE plans SET reseller_price=? WHERE id=?", (float(text), plid))
            conn.commit()
            conn.close()
            await update.message.reply_text(f"✅ Reseller price updated to ৳{text}")
        except:
            await update.message.reply_text("❌ Invalid number.")
    elif state == ADMIN_SET_RESFEE:
        set_setting("reseller_fee", text)
        await update.message.reply_text(f"✅ Reseller fee updated to ৳{text}")
    elif state == ADMIN_SET_CHANNEL:
        set_setting("main_channel", text)
        await update.message.reply_text("✅ Main channel updated!")
    elif state == ADMIN_SET_DL:
        set_setting("download_link", text)
        await update.message.reply_text("✅ Download link updated!")
    elif state == ADMIN_BROADCAST:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT user_id FROM users")
        uids = [r[0] for r in c.fetchall()]
        conn.close()
        sent = 0
        for uid in uids:
            try:
                await context.bot.send_message(uid, text)
                sent += 1
                await asyncio.sleep(0.05)
            except:
                pass
        await update.message.reply_text(f"✅ Sent to {sent} users.")

async def send_db_backup(bot):
    try:
        for adm in ADMIN_IDS:
            await bot.send_document(chat_id=adm, document=open(DB_FILE, "rb"), caption=f"💾 DB Backup - {now_bst()}")
    except Exception as e:
        logger.error(f"Backup error: {e}")

async def backup_scheduler(app):
    while True:
        try:
            now = datetime.now(BST)
            if now.hour in [12, 23] and now.minute == 0:
                await send_db_backup(app.bot)
                await asyncio.sleep(70)
            await asyncio.sleep(30)
        except Exception as e:
            logger.error(f"Scheduler error: {e}")
            await asyncio.sleep(60)

# ==================== WEB SERVER + F9BAZAR CALLBACK ====================
SUCCESS_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>SABBIR X STORE - Payment Processing</title>
<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
body { min-height: 100vh; display: flex; justify-content: center; align-items: center; background: #f4f8ff; font-family: Arial, sans-serif; color: #142b50; padding: 20px; }
.container { width: 100%; max-width: 390px; background: #ffffff; border-radius: 25px; padding: 35px 25px; text-align: center; box-shadow: 0 12px 45px rgba(25, 91, 180, 0.10); border: 1px solid #e5efff; }
.logo { width: 85px; height: 85px; border-radius: 50%; object-fit: cover; border: 3px solid #e4efff; padding: 3px; margin-bottom: 12px; }
.brand { font-size: 21px; font-weight: 800; letter-spacing: 1px; color: #1456b8; }
.line { width: 45px; height: 4px; background: #2878e8; border-radius: 10px; margin: 18px auto 30px; }
.loader { width: 105px; height: 105px; border-radius: 50%; border: 7px solid #e7f0ff; border-top: 7px solid #1768d4; border-right: 7px solid #1768d4; margin: auto; animation: spin 1.2s linear infinite; }
@keyframes spin { 100% { transform: rotate(360deg); } }
h2 { font-size: 23px; margin-top: 28px; color: #1456b8; }
.subtitle { font-size: 13px; color: #8291a8; line-height: 1.7; margin-top: 12px; }
.status { background: #edf5ff; color: #1768d4; padding: 12px; border-radius: 12px; margin-top: 25px; font-size: 13px; font-weight: bold; }
.timer-box { margin-top: 25px; padding: 18px; background: #f7faff; border: 1px solid #e5efff; border-radius: 15px; }
.timer-label { font-size: 12px; color: #8998ae; margin-bottom: 8px; }
.timer { font-size: 30px; font-weight: 800; color: #1768d4; font-variant-numeric: tabular-nums; }
.note { font-size: 11px; color: #9aa7b8; margin-top: 25px; line-height: 1.7; }
.footer { margin-top: 22px; font-size: 11px; color: #1768d4; font-weight: bold; }
</style>
</head>
<body>
<div class="container">
    <img class="logo" src="https://i.ibb.co.com/0pB5LVvR/file-00000000d2bc821192303ea9592a7ed8.png" alt="SABBIR X STORE Logo">
    <div class="brand">SABBIR X STORE</div>
    <div class="line"></div>
    <div class="loader"></div>
    <h2 id="title">Your payment is processing</h2>
    <p class="subtitle" id="sub">Your payment has been completed successfully. We are notifying the bot to add your balance or deliver your product.</p>
    <div class="status" id="status">● NOTIFYING TELEGRAM BOT...</div>
    <div class="timer-box">
        <div class="timer-label">PROCESSING TIME</div>
        <div class="timer" id="timer">00:00</div>
    </div>
    <p class="note">Please do not close this page.<br>Your request is being processed.</p>
    <div class="footer">SECURE PAYMENT • SABBIR X STORE</div>
</div>
<script>
let seconds = 0;
setInterval(() => {
    seconds++;
    let min = Math.floor(seconds / 60);
    let sec = seconds % 60;
    document.getElementById("timer").textContent = String(min).padStart(2, "0") + ":" + String(sec).padStart(2, "0");
}, 1000);

const params = new URLSearchParams(window.location.search);
const txid = params.get("transactionId") || params.get("transaction_id") || "";
const token = params.get("token") || "";
let tries = 0;

async function checkNotify() {
    tries++;
    try {
        const res = await fetch(`/api/notify?transactionId=${encodeURIComponent(txid)}&token=${encodeURIComponent(token)}`);
        const d = await res.json();
        if (d.status === "ok") {
            document.getElementById("title").textContent = "Payment Successful!";
            document.getElementById("sub").textContent = d.message || "Delivered to your Telegram!";
            document.getElementById("status").textContent = "● COMPLETED";
            document.getElementById("status").style.background = "#e6f9ed";
            document.getElementById("status").style.color = "#198754";
            return;
        }
        if (tries < 8) setTimeout(checkNotify, 2000);
        else document.getElementById("status").textContent = "● " + (d.message || "PENDING");
    } catch (e) {
        if (tries < 8) setTimeout(checkNotify, 2000);
    }
}
checkNotify();
</script>
</body>
</html>"""

async def handle_pay_success(request):
    return web.Response(text=SUCCESS_HTML, content_type="text/html")

async def handle_pay_cancel(request):
    return web.Response(text="<h3>Payment Cancelled. Return to Telegram.</h3>", content_type="text/html")

async def process_f9_payment(txid, token, bot):
    ok, vdata = await asyncio.get_event_loop().run_in_executor(None, f9_verify_payment, txid)
    if not ok or vdata.get("status") != "COMPLETED":
        return web.json_response({"status": "error", "message": f"Not completed ({vdata.get('status', 'pending')})"})

    meta = vdata.get("metadata") or {}
    if isinstance(meta, str):
        try: meta = json.loads(meta)
        except: meta = {}
    local_txid = meta.get("local_txid", "")

    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    if local_txid:
        c.execute("SELECT * FROM payments WHERE local_txid=?", (local_txid,))
    else:
        c.execute("SELECT * FROM payments WHERE secret_token=?", (token,))
    pay = c.fetchone()
    if not pay:
        conn.close()
        return web.json_response({"status": "error", "message": "Record not found"})
    pay = dict(pay)

    if pay["status"] == "COMPLETED":
        conn.close()
        return web.json_response({"status": "ok", "message": "Already processed! Check Telegram."})
    if token and pay["secret_token"] != token:
        conn.close()
        return web.json_response({"status": "error", "message": "Invalid secret token"})

    c.execute("UPDATE payments SET status='COMPLETED', f9_txid=? WHERE id=?", (txid, pay["id"]))
    u = get_user(pay["user_id"])

    if pay["purpose"] == "deposit":
        amt = pay["amount"]
        c.execute("UPDATE users SET balance = balance + ?, total_deposited = total_deposited + ? WHERE user_id=?",
                  (amt, amt, u["user_id"]))
        c.execute("INSERT INTO transactions (user_id, type, amount, details, created_at) VALUES (?, 'Deposit', ?, ?, ?)",
                  (u["user_id"], amt, f"F9Bazar {txid}", now_bst()))
        conn.commit()
        conn.close()
        new_bal = u["balance"] + amt
        await bot.send_message(
            chat_id=u["user_id"],
            text=f"✅ <b>Payment Successful!</b>\n\n💰 <b>৳{amt:.2f}</b> has been added to your wallet!\n💵 New Balance: <b>৳{new_bal:.2f}</b>\n🆔 TX: <code>{txid}</code>\n\nThank you for topping up!",
            parse_mode="HTML"
        )
        return web.json_response({"status": "ok", "message": "Balance added successfully!"})

    elif pay["purpose"] == "order":
        pdata = json.loads(pay["purpose_data"])
        ok_key, key = await asyncio.get_event_loop().run_in_executor(
            None, panel_buy_key, pdata["pid"], pdata["duration"], pdata.get("device_id", "")
        )
        if not ok_key:
            conn.close()
            await bot.send_message(u["user_id"], f"⚠️ Payment received (৳{pay['amount']:.2f}) but panel error: {key}. Admin notified.")
            return web.json_response({"status": "error", "message": "Panel error"})

        c.execute("""INSERT INTO orders (user_id, product_name, pid, duration, amount, payment_method, license_key, created_at)
                     VALUES (?, ?, ?, ?, ?, 'F9Bazar', ?, ?)""",
                  (u["user_id"], pdata["name"], pdata["pid"], pdata["duration"], pay["amount"], key, now_bst()))
        c.execute("UPDATE users SET total_spent = total_spent + ? WHERE user_id=?", (pay["amount"], u["user_id"]))
        c.execute("INSERT INTO transactions (user_id, type, amount, details, created_at) VALUES (?, 'Purchase', ?, ?, ?)",
                  (u["user_id"], -pay["amount"], f"{pdata['name']} ({pdata['duration']})", now_bst()))

        if u["referrer_id"]:
            comm = round(pay["amount"] * 0.25, 2)
            c.execute("UPDATE users SET balance = balance + ?, ref_earned = ref_earned + ? WHERE user_id=?",
                      (comm, comm, u["referrer_id"]))
            try:
                await bot.send_message(u["referrer_id"], f"🎁 You earned ৳{comm:.2f} referral commission!")
            except:
                pass
        conn.commit()
        conn.close()

        await bot.send_message(
            chat_id=u["user_id"],
            text=(
                f"✅ <b>Payment Successful!</b>\n\n"
                f"📦 Product: <b>{pdata['name']}</b>\n"
                f"⏱️ Duration: <b>{pdata['duration']}</b>\n"
                f"💰 Amount: <b>৳{pay['amount']:.2f}</b>\n\n"
                f"🔑 <b>YOUR KEY:</b>\n<code>{key}</code>\n\n"
                f"Thank you for purchasing!"
            ),
            parse_mode="HTML"
        )
        return web.json_response({"status": "ok", "message": "Key delivered to Telegram!"})

    conn.close()
    return web.json_response({"status": "ok", "message": "Processed"})

async def handle_api_notify(request):
    txid = request.query.get("transactionId") or request.query.get("transaction_id") or ""
    token = request.query.get("token") or ""
    if not txid:
        return web.json_response({"status": "error", "message": "Missing transactionId"})
    return await process_f9_payment(txid, token, request.app["bot"])

async def handle_f9_webhook_post(request):
    try:
        data = await request.json()
    except:
        data = await request.post()
    txid = data.get("transaction_id") or data.get("transactionId") or ""
    token = data.get("token") or ""
    return await process_f9_payment(txid, token, request.app["bot"])

async def handle_telegram_webhook(request):
    try:
        data = await request.json()
        update = Update.de_json(data, request.app["ptb_app"].bot)
        asyncio.create_task(request.app["ptb_app"].process_update(update))
        return web.Response(text="OK")
    except Exception as e:
        logger.error(f"Webhook error: {e}")
        return web.Response(text="OK")

async def run_web_server(ptb_app):
    web_app = web.Application()
    web_app["bot"] = ptb_app.bot
    web_app["ptb_app"] = ptb_app

    web_app.router.add_post("/webhook", handle_telegram_webhook)
    web_app.router.add_get("/pay/success", handle_pay_success)
    web_app.router.add_get("/pay/cancel", handle_pay_cancel)
    web_app.router.add_get("/api/notify", handle_api_notify)
    web_app.router.add_post("/api/notify", handle_f9_webhook_post)
    web_app.router.add_get("/", lambda r: web.Response(text="SABBIR X STORE BOT RUNNING"))

    runner = web.AppRunner(web_app)
    await runner.setup()
    port = int(os.getenv("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"Web server running on port {port}")

    base_url = WEBHOOK_BASE_URL
    if base_url:
        webhook_url = f"{base_url}/webhook"
        try:
            await ptb_app.bot.set_webhook(url=webhook_url, allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)
            logger.info(f"Telegram Webhook auto-set to: {webhook_url}")
        except Exception as e:
            logger.error(f"Failed to set webhook: {e}")

async def main():
    init_db()
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(MessageHandler(filters.CONTACT, contact_handler))
    app.add_handler(CallbackQueryHandler(cb_router))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))

    await app.initialize()
    await app.start()
    await run_web_server(app)
    asyncio.create_task(backup_scheduler(app))

    logger.info("SABBIR X STORE WEBHOOK BOT STARTED!")
    while True:
        await asyncio.sleep(3600)

if __name__ == "__main__":
    asyncio.run(main())
