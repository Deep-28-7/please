"""
═══════════════════════════════════════════════
  SRC EXTRACTOR v3 — FINAL (VALUES SET)
  Deploy: App me sirf BOT_TOKEN dalo!
═══════════════════════════════════════════════
"""

import os
import re
import io
import time
import math
import json
import asyncio
from datetime import datetime

from pyrogram import Client, filters
from pyrogram.errors import FloodWait, RPCError
from pyrogram.types import (
    Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
)

from pymongo import MongoClient
from PIL import Image, ImageDraw, ImageFont
import qrcode

# ═══════════════ CONFIG (SAB SET HO GAYA ✅) ═══════════════
API_ID = 38918255
API_HASH = "3eb1bb3f01b4acf68d5ce621139d8e5e"
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")   # app me dalo!
OWNER_ID = 6871050893
UPI_ID = "acharjee-1@ptaxis"
UPI_NAME = "SRC EXTRACTOR"
MONGO_URL = "mongodb+srv://deepacharjee00998_db_user:n5D7HTpO81LoSqJp@cluster0.snsugra.mongodb.net/?appName=Cluster0"
DB_FILE = "database.json"

print("⚡ SRC EXTRACTOR v3 starting...")

# ═══════════════ MONGODB STORAGE ═══════════════
if MONGO_URL:
    try:
        _mc = MongoClient(MONGO_URL)
        _mc.server_info()
        users_col = _mc["src_extractor"]["users"]
        files_col = _mc["src_extractor"]["files"]
        print("💾 MongoDB: CONNECTED")
    except Exception as e:
        print(f"⚠️ MongoDB failed ({e}) — JSON fallback")
        users_col = None; files_col = None
else:
    users_col = None; files_col = None
    print("⚠️ MONGO_URL not set — JSON fallback")

def db_all():
    if users_col is not None:
        return [d for d in users_col.find({})]
    if os.path.exists(DB_FILE):
        with open(DB_FILE) as f:
            data = json.load(f)
        return data.values()
    return []

def db_get(uid):
    uid = str(uid)
    if users_col is not None:
        doc = users_col.find_one({"_id": uid})
        if doc:
            doc.pop("_id", None)
            return doc
        return default_user()
    local = {}
    if os.path.exists(DB_FILE):
        with open(DB_FILE) as f:
            local = json.load(f)
    return local.get(uid) or default_user()

def db_set(uid, data):
    uid = str(uid)
    if users_col is not None:
        users_col.update_one({"_id": uid},
            {"$set": data}, upsert=True)
    else:
        local = {}
        if os.path.exists(DB_FILE):
            with open(DB_FILE) as f:
                local = json.load(f)
        local[uid] = data
        with open(DB_FILE, "w") as f:
            json.dump(local, f)

def db_update(uid, data):
    cur = db_get(uid)
    cur.update(data)
    db_set(uid, cur)

def default_user():
    return {
        "dest": None, "dest_name": None,
        "premium_until": 0, "total_paid": 0,
        "checkpoint": None, "last_completed": None,
        "settings": {
            "custom_caption": "", "promo": "",
            "hyperlink_rule": "", "watermark_text": "",
            "thumbnail": None, "rename_rule": "",
        }
    }

# ═══════════════ SESSION MANAGER ═══════════════
def restore_session_file():
    if os.path.exists("user.session") and os.path.getsize("user.session") > 5:
        return
    if files_col is not None:
        doc = files_col.find_one({"_id": "user_session"})
        if doc and doc.get("data") and len(doc["data"]) > 5:
            with open("user.session", "wb") as f:
                f.write(doc["data"])
            print("👤 Session: RESTORED from MongoDB ✅")
            return
    if os.path.exists("user.session.bak") and \
            os.path.getsize("user.session.bak") > 5:
        with open("user.session.bak", "rb") as f:
            d = f.read()
        with open("user.session", "wb") as f:
            f.write(d)
        print("👤 Session: RESTORED from backup ✅")

def backup_session_file():
    if not os.path.exists("user.session"):
        return
    if os.path.getsize("user.session") < 5:
        return
    with open("user.session", "rb") as f:
        data = f.read()
    if files_col is not None:
        files_col.update_one({"_id": "user_session"},
            {"$set": {"data": data}}, upsert=True)
    try:
        with open("user.session.bak", "wb") as f:
            f.write(data)
    except Exception:
        pass

def has_user_session():
    return (os.path.exists("user.session") and
            os.path.getsize("user.session") > 5)

def get_user_client():
    if has_user_session():
        return Client("user", api_id=API_ID, api_hash=API_HASH)
    return None

# ═══════════════ STATES ═══════════════
USER_STATE = {}
ACTIVE_TASKS = {}
PENDING_PAYMENTS = {}
MSG_SETTINGS = {}

# ═══════════════ UTILITIES ═══════════════
def fmt_size(n):
    if not n: return "0 B"
    if n < 1024: return f"{n} B"
    if n < 1024**2: return f"{n/1024:.1f} KB"
    if n < 1024**3: return f"{n/1024**2:.1f} MB"
    return f"{n/1024**3:.2f} GB"

def progress_bar(pct):
    done = int(pct / 5)
    return "▰" * done + "▱" * (20 - done)

def parse_link(link):
    link = (link or "").strip()
    m = re.match(r"https?://t\.me/c/(\d+)/(\d+)", link)
    if m:
        return int("-100" + m.group(1)), int(m.group(2))
    m = re.match(r"https?://t\.me/(?:s/)?([^/\s]+)/(\d+)", link)
    if m and m.group(1) != "c":
        return m.group(1), int(m.group(2))
    return None, None

def is_premium(uid):
    return db_get(uid).get("premium_until", 0) > time.time()

def apply_hyperlink(text, rule):
    if not text or not rule or "|" not in rule:
        return text
    old, new = rule.split("|", 1)
    old, new = old.strip(), new.strip()
    if old.lower() == "all":
        return re.sub(r'https?://\S+|t\.me/\S+|www\.\S+', new, text)
    return text.replace(old, new)

def get_watermarked(image_bytes, text_str):
    img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    W, H = img.size
    font_size = max(16, min(W, H) // 18)
    try:
        font = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            font_size)
    except Exception:
        font = ImageFont.load_default()
    tmp = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    bbox = d.textbbox((0, 0), text_str, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = W - tw - int(W * 0.04)
    y = H - th - int(H * 0.04)
    d.text((x + 2, y + 2), text_str, font=font, fill=(0, 0, 0, 160))
    d.text((x, y), text_str, font=font, fill=(255, 255, 255, 200))
    out = Image.alpha_composite(img, tmp).convert("RGB")
    buf = io.BytesIO()
    out.save(buf, format="JPEG", quality=92)
    return buf.getvalue()

# ═══════════════ BOT ═══════════════
bot = Client("src_bot", api_id=API_ID, api_hash=API_HASH,
            bot_token=BOT_TOKEN)

# ═══════════════ UI ═══════════════
def main_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🚀 Start Forwarding Now", callback_data="menu_forward")],
        [InlineKeyboardButton("⚙️ Permanent Settings", callback_data="menu_setting"),
         InlineKeyboardButton("💎 Buy VIP Plan", callback_data="menu_buy")],
        [InlineKeyboardButton("↩️ Resume Last Task", callback_data="menu_resume"),
         InlineKeyboardButton("🧑‍💻 My Status", callback_data="menu_status")],
        [InlineKeyboardButton("❓ Help & Guide", callback_data="menu_help")],
        [InlineKeyboardButton("🛑 Stop Task", callback_data="insta_stop")],
    ])

def mode_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🌐 Public Forward", callback_data="mode_public"),
         InlineKeyboardButton("🔒 Private Forward", callback_data="mode_private")],
        [InlineKeyboardButton("👥 Group / Forum Transfer", callback_data="mode_group")],
        [InlineKeyboardButton("🔙 Back", callback_data="menu_main")],
    ])

def settings_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📝 Caption", callback_data="s_caption"),
         InlineKeyboardButton("📢 Promo", callback_data="s_promo")],
        [InlineKeyboardButton("🔗 Hyperlink", callback_data="s_link"),
         InlineKeyboardButton("🖼️ Thumbnail", callback_data="s_thumb")],
        [InlineKeyboardButton("💧 Watermark", callback_data="s_wm"),
         InlineKeyboardButton("✏️ Rename", callback_data="s_rename")],
        [InlineKeyboardButton("🗑 Clear All Settings", callback_data="s_clear")],
        [InlineKeyboardButton("🔙 Back", callback_data="menu_main")],
    ])

# ═══════════════ PLANS ═══════════════
PLANS = {
    "1":  (1, 15,  ""),
    "3":  (3, 40,  ""),
    "5":  (5, 60,  ""),
    "7":  (7, 80,  ""),
    "15": (15, 140, ""),
    "30": (30, 250, "⭐ BEST VALUE"),
}

# ═══════════════ /START ═══════════════
@bot.on_message(filters.command("start"))
async def start_cmd(_, m: Message):
    uid = m.from_user.id
    ud = db_get(uid)
    db_update(uid, {"last_seen": time.time()})
    prem = "💎 VIP ACTIVE" if is_premium(uid) else "🆓 Free Plan"
    dest = ud.get("dest_name") or "❌ Not Set"
    sess = "✅ Connected" if has_user_session() else "❌ Not Connected"
    cp = ud.get("checkpoint")
    extra = []
    if cp:
        extra = [[InlineKeyboardButton(
            f"↩️ Resume Task (from msg {cp.get('next', '?')})",
            callback_data="do_resume")]]
    await m.reply(
        "**⚡ ━━━━ SRC EXTRACTOR ━━━━ ⚡**\n\n"
        f"👤 **Plan:** {prem}\n"
        f"📱 **Account:** {sess}\n"
        f"📤 **Destination:** {dest}\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "**🔥 Features:**\n"
        "▫️ Public / Private / Forum transfer\n"
        "▫️ 💧 Watermark • 🖼 Thumbnail • 🔗 Hyperlink\n"
        "▫️ ⏸️ Checkpoint + Resume\n"
        "▫️ 🌀 PRO TURBO live pipeline\n"
        "▫️ 💳 Instant UPI payment",
        reply_markup=InlineKeyboardMarkup(main_menu().inline_keyboard + extra))

# ═══════════════ LOGIN / LOGOUT / RESET ═══════════════
@bot.on_message(filters.command("login"))
async def login_cmd(_, m: Message):
    if has_user_session():
        await m.reply("✅ **Already Logged In!**")
        return
    USER_STATE[m.from_user.id] = {"step": "login_phone"}
    await m.reply(
        "📱 **LOGIN**\n\n"
        "Apna phone number bhejo: `+919876543210`")

@bot.on_message(filters.command("logout"))
async def logout_cmd(_, m: Message):
    removed = False
    for f in ("user.session", "user.session.bak"):
        if os.path.exists(f):
            os.remove(f); removed = True
    if files_col is not None:
        files_col.delete_one({"_id": "user_session"})
    ud = db_get(m.from_user.id)
    ud["checkpoint"] = None
    db_set(m.from_user.id, ud)
    await m.reply("✅ **Logged out!** Session + checkpoint clear."
                  if removed else "ℹ️ Koi session nahi tha.")

@bot.on_message(filters.command("reset"))
async def reset_cmd(_, m: Message):
    db_set(m.from_user.id, default_user())
    USER_STATE.pop(m.from_user.id, None)
    await m.reply(
        "🔄 **Full Account Reset!**\n\n"
        "▫️ Settings cleared ▫️ Destination cleared\n"
        "▫️ Checkpoints cleared\n\nNaya setup: `/setchannel`",
        reply_markup=main_menu())

# ═══════════════ /SETCHANNEL ═══════════════
@bot.on_message(filters.command("setchannel"))
async def setchannel_cmd(_, m: Message):
    USER_STATE[m.from_user.id] = {"step": "set_dest"}
    await m.reply(
        "📤 **SET DESTINATION**\n\n"
        "1️⃣ Channel ka **@username ya link** bhejo\n"
        "2️⃣ Ya koi message **forward** karo\n\n"
        "⚠️ Bot ko destination me **Admin** banao!")

async def handle_destination(m: Message):
    uid = m.from_user.id
    if m.forward_from_chat:
        chat_id = m.forward_from_chat.id
        name = m.forward_from_chat.title
    elif m.text:
        try:
            chat = await bot.get_chat(m.text.strip())
            chat_id, name = chat.id, (chat.title or chat.username)
        except RPCError:
            await m.reply("❌ Invalid channel! Dobara try karo.")
            return
    else:
        await m.reply("❌ Text ya forwarded message bhejo.")
        return
    db_update(uid, {"dest": chat_id, "dest_name": name})
    USER_STATE.pop(uid, None)
    await m.reply(
        f"✅ **Destination Saved!**\n\n📌 `{name}`\n🆔 `{chat_id}`",
        reply_markup=mode_menu())

# ═══════════════ /RESUME ═══════════════
@bot.on_message(filters.command("resume"))
async def resume_cmd(_, m: Message):
    await do_resume(m.from_user.id, m)

async def do_resume(uid, reply_msg=None):
    ud = db_get(uid)
    cp = ud.get("checkpoint")
    if not cp:
        if reply_msg and hasattr(reply_msg, "reply"):
            await reply_msg.reply("ℹ️ Koi saved checkpoint nahi hai.")
        return
    start, end = cp.get("next"), cp.get("end")
    if start is None or end is None or start > end:
        if reply_msg and hasattr(reply_msg, "reply"):
            await reply_msg.reply("✅ Task already complete!")
        return
    db_update(uid, {"checkpoint": None})
    if reply_msg and hasattr(reply_msg, "reply"):
        await reply_msg.reply(
            f"**↩️ RESUMING TASK**\n"
            f"`{start}` → `{end}` ({end - start + 1} messages)")
    asyncio.create_task(
        run_transfer(uid, cp["chat"], start, end,
                     cp.get("mode", "public"), resumed=True))

# ═══════════════ /STOP ═══════════════
@bot.on_message(filters.command("stop"))
async def stop_cmd(_, m: Message):
    task = ACTIVE_TASKS.get(m.from_user.id)
    if task:
        task["stop"] = True
        await m.reply("🛑 **Stopping...** Checkpoint save ho raha hai.")
    else:
        await m.reply("ℹ️ Koi active task nahi hai.")

# ═══════════════ 💳 PAYMENT MODULE ═══════════════
def make_upi_link(amount, note):
    return (f"upi://pay?pa={UPI_ID}"
            f"&pn={UPI_NAME.replace(' ', '%20')}"
            f"&am={amount}&cu=INR"
            f"&tn={note.replace(' ', '%20')}")

def make_upi_qr(amount, note):
    img = qrcode.make(make_upi_link(amount, note))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

async def activate_premium(uid, days, plan_key=""):
    d = db_get(uid)
    base = max(d.get("premium_until", 0), time.time())
    d["premium_until"] = base + int(days) * 86400
    d["total_paid"] = d.get("total_paid", 0) + \
        PLANS.get(plan_key, (0, 0, ""))[1]
    db_set(uid, d)
    exp = datetime.fromtimestamp(d["premium_until"])
    try:
        await bot.send_message(uid,
            f"**💎 PREMIUM ACTIVATED!**\n\n"
            f"✅ {days} Days VIP added\n"
            f"⏰ Expires: `{exp.strftime('%d %b %Y')}`\n\n"
            f"**Unlimited Transfer** unlocked! 🚀")
    except Exception:
        pass

async def show_payment(c: CallbackQuery, plan_key: str):
    days, price, tag = PLANS.get(plan_key, (0, 0, ""))
    if not days:
        await c.answer("Invalid plan!", show_alert=True)
        return
    note = f"SRC{c.from_user.id}VIP{plan_key}"
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("💳 Pay via UPI App",
                              url=make_upi_link(price, note))],
        [InlineKeyboardButton("📸 I Have Paid — Send Proof",
                              callback_data=f"paid_{plan_key}")],
        [InlineKeyboardButton("🔙 Back to Plans",
                              callback_data="menu_buy")],
    ])
    if not UPI_ID:
        await c.answer("⚠️ Owner ne UPI_ID set nahi ki!", show_alert=True)
        return
    await c.message.reply_photo(
        io.BytesIO(make_upi_qr(price, note)),
        caption=(f"**💳 UPI PAYMENT**\n"
                 f"━━━━━━━━━━━━━━━━━━\n"
                 f"📦 **Plan:** {days} Days {tag}\n"
                 f"💰 **Amount:** ₹{price}\n"
                 f"━━━━━━━━━━━━━━━━━━\n"
                 f"**UPI ID:** `{UPI_ID}`\n"
                 f"**Name:** `{UPI_NAME}`\n\n"
                 f"1️⃣ QR scan karo ya button dabao\n"
                 f"2️⃣ Exact ₹{price} pay karo\n"
                 f"3️⃣ Screenshot lo\n"
                 f"4️⃣ **I Have Paid** dabao → screenshot bhejo\n\n"
                 f"⚡ Approve hote hi **instant activation!**"),
        reply_markup=kb)

async def handle_paid(c: CallbackQuery):
    plan_key = c.data.split("_")[1]
    days, price, tag = PLANS.get(plan_key, (0, 0, ""))
    PENDING_PAYMENTS[c.from_user.id] = {
        "plan": plan_key, "days": days, "price": price, "msg": c.message.id}
    await c.message.reply(
        f"📸 **Payment Proof Bhejo!**\n\n"
        f"Ab **payment ka screenshot** bhejo (photo).\n"
        f"📦 {days} Days | 💰 ₹{price}\n\n"
        f"Owner verify karke activate kar denge. 🙏")
    await c.answer()

@bot.on_message(filters.photo)
async def photo_proof_handler(_, m: Message):
    uid = m.from_user.id
    state = USER_STATE.get(uid)
    if state and state.get("step") in ("login_code", "login_2fa"):
        return
    if state and state.get("step") == "set_thumb":
        d = db_get(uid)
        d.setdefault("settings", {})["thumbnail"] = m.photo.file_id
        db_set(uid, d)
        USER_STATE.pop(uid, None)
        await m.reply("✅ **🖼️ Thumbnail saved!**")
        return
    if state and state.get("step") == "set_dest" and m.forward_from_chat:
        await handle_destination(m)
        return
    if uid in PENDING_PAYMENTS:
        p = PENDING_PAYMENTS[uid]
        tag_txt = PLANS.get(p["plan"], (0, 0, ""))[2]
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Approve & Activate",
                                  callback_data=f"payok_{uid}"),
             InlineKeyboardButton("❌ Reject",
                                  callback_data=f"payno_{uid}")],
            [InlineKeyboardButton("👤 User Info",
                                  callback_data=f"uinfo_{uid}")],
        ])
        if OWNER_ID:
            await bot.send_photo(
                OWNER_ID, m.photo.file_id,
                caption=(f"**💳 PAYMENT PROOF**\n\n"
                         f"👤 User: `{uid}`\n"
                         f"📦 Plan: **{p['days']} Days**\n"
                         f"💰 Price: **₹{p['price']}**\n"
                         f"{tag_txt}"),
                reply_markup=kb)
            await m.reply(
                "✅ **Screenshot owner ko bhej diya!**\n"
                "Verification ke baad activate ho jayega. 🙏")
    return

async def handle_pay_approve(c: CallbackQuery):
    if c.from_user.id != OWNER_ID:
        await c.answer("Admin only!", show_alert=True)
        return
    uid = int(c.data.split("_")[1])
    p = PENDING_PAYMENTS.get(uid)
    if not p:
        await c.answer("Payment session expired!", show_alert=True)
        return
    await activate_premium(uid, p["days"], p["plan"])
    PENDING_PAYMENTS.pop(uid, None)
    try:
        await c.message.edit_caption(
            (c.message.caption.markdown or "Payment") +
            "\n\n✅ **APPROVED & ACTIVATED!**")
    except Exception:
        pass
    await c.answer("Premium activated! ✅")

async def handle_pay_reject(c: CallbackQuery):
    if c.from_user.id != OWNER_ID:
        await c.answer("Admin only!", show_alert=True)
        return
    uid = int(c.data.split("_")[1])
    p = PENDING_PAYMENTS.pop(uid, None)
    if p:
        try:
            await bot.send_message(uid,
                "❌ **Payment Rejected!** Dobara `/buy` se try karo.")
        except Exception:
            pass
    try:
        await c.message.edit_caption(
            (c.message.caption.markdown or "Payment") + "\n\n❌ **REJECTED**")
    except Exception:
        pass
    await c.answer("Rejected.")

async def handle_uinfo(c: CallbackQuery):
    if c.from_user.id != OWNER_ID:
        await c.answer("Admin only!", show_alert=True)
        return
    uid = int(c.data.split("_")[1])
    ud = db_get(uid)
    await c.answer(
        f"ID: {uid}\n"
        f"Plan: {'VIP' if is_premium(uid) else 'Free'}\n"
        f"Total Paid: ₹{ud.get('total_paid', 0)}",
        alert=True)

# ═══════════════ /BUY /MYPLAN ═══════════════
@bot.on_message(filters.command(["buy", "buypremium"]))
async def buy_cmd(_, m: Message):
    rows = []
    for key, (d, p, tag) in PLANS.items():
        txt = f"{d} Day — ₹{p}" + (f" {tag}" if tag else "")
        rows.append([InlineKeyboardButton(txt, callback_data=f"plan_{key}")])
    rows.append([InlineKeyboardButton("🔙 Back", callback_data="menu_main")])
    await m.reply(
        "**💎 ━━━ PREMIUM VIP PLANS ━━━ 💎**\n\n"
        "🔹 Unlimited range transfer\n"
        "🔹 ⚡ PRO TURBO high-speed mode\n"
        "🔹 Full settings access\n"
        "🔹 Priority support\n"
        "🔹 Instant UPI payment\n\n"
        "_₹8.33/day — 30 Day plan (Best Value)_",
        reply_markup=InlineKeyboardMarkup(rows))

@bot.on_message(filters.command("myplan"))
async def myplan_cmd(_, m: Message):
    uid = m.from_user.id
    if is_premium(uid):
        exp = db_get(uid)["premium_until"]
        days = math.ceil((exp - time.time()) / 86400)
        await m.reply(
            f"**💎 VIP ACTIVE**\n\n"
            f"⏰ Expires: `{datetime.fromtimestamp(exp).strftime('%d %b %Y')}`\n"
            f"📅 Days left: **{days}**")
    else:
        await m.reply("🆓 **Free plan active.**\nUpgrade: `/buy`")

@bot.on_message(filters.command("addpremium") & filters.user(OWNER_ID))
async def addpremium_cmd(_, m: Message):
    try:
        _, target, days = m.text.split()
        d = db_get(int(target))
        base = max(d.get("premium_until", 0), time.time())
        d["premium_until"] = base + int(days) * 86400
        db_set(int(target), d)
        await m.reply(f"✅ Premium `{days}` days → `{target}`")
        try:
            await bot.send_message(int(target),
                f"💎 **Premium Activated!** {days} days added.")
        except Exception:
            pass
    except Exception:
        await m.reply("Usage: `/addpremium user_id days`")

@bot.on_message(filters.command("stats") & filters.user(OWNER_ID))
async def stats_cmd(_, m: Message):
    total = premium = count = 0
    for doc in db_all():
        count += 1
        total += doc.get("total_paid", 0)
        if doc.get("premium_until", 0) > time.time():
            premium += 1
    await m.reply(
        f"**📊 BOT STATS**\n"
        f"━━━━━━━━━━━━━━\n"
        f"👥 Total Users: `{count}`\n"
        f"💎 Active VIP: `{premium}`\n"
        f"💰 Earnings: `₹{total}`")

# ═══════════════ PERMANENT SETTINGS ═══════════════
async def set_setting(m, key, val, label):
    d = db_get(m.from_user.id)
    d.setdefault("settings", {})[key] = val
    db_set(m.from_user.id, d)
    await m.reply(f"✅ **{label}** saved:\n`{(val or '')[:200]}`")

@bot.on_message(filters.command("caption"))
async def caption_cmd(_, m: Message):
    t = m.text.replace("/caption", "", 1).strip()
    if not t:
        await m.reply("Usage: `/caption Your custom text`")
        return
    await set_setting(m, "custom_caption", t, "📝 Custom Caption")

@bot.on_message(filters.command("promo"))
async def promo_cmd(_, m: Message):
    t = m.text.replace("/promo", "", 1).strip()
    if not t:
        await m.reply("Usage: `/promo @yourchannel`")
        return
    await set_setting(m, "promo", t, "📢 Promo")

@bot.on_message(filters.command("hyperlink"))
async def hyperlink_cmd(_, m: Message):
    t = m.text.replace("/hyperlink", "", 1).strip()
    if "|" not in t:
        await m.reply(
            "🔗 **Hyperlink Replace**\n\n"
            "• `/hyperlink old_link|new_link`\n"
            "• `/hyperlink all|new_link`\n\n"
            "Example: `/hyperlink all|t.me/MyChannel`")
        return
    await set_setting(m, "hyperlink_rule", t, "🔗 Hyperlink Rule")

@bot.on_message(filters.command("rename"))
async def rename_cmd(_, m: Message):
    t = m.text.replace("/rename", "", 1).strip()
    if not t:
        await m.reply(
            "✏️ **Rename Rule**\n\n"
            "`file` = original filename\n"
            "Example: `/rename file [MyBot]`\n"
            "Clear: `/rename clear`")
        return
    if t == "clear": t = ""
    await set_setting(m, "rename_rule", t, "✏️ Rename Rule")

@bot.on_message(filters.command("watermark"))
async def watermark_cmd(_, m: Message):
    t = m.text.replace("/watermark", "", 1).strip()
    if not t:
        await m.reply(
            "💧 **Watermark**\n\n"
            "• `/watermark MyText` — ON\n"
            "• `/watermark off` — OFF\n\n"
            "Photos pe lagta hai.")
        return
    await set_setting(m, "watermark_text",
                       "" if t.lower() == "off" else t, "💧 Watermark")

@bot.on_message(filters.command("thumbnail"))
async def thumbnail_cmd(_, m: Message):
    if m.photo:
        await set_setting(m, "thumbnail", m.photo.file_id,
                          "🖼️ Custom Thumbnail")
        return
    t = (m.text or "").replace("/thumbnail", "", 1).strip()
    if "off" in t:
        d = db_get(m.from_user.id)
        d.get("settings", {}).pop("thumbnail", None)
        db_set(m.from_user.id, d)
        await m.reply("✅ Thumbnail removed.")
    else:
        await m.reply("🖼️ Photo bhejo, ya `/thumbnail off`.")

@bot.on_message(filters.command("clearsettings"))
async def clear_settings_cmd(_, m: Message):
    d = db_get(m.from_user.id)
    d["settings"] = default_user()["settings"]
    db_set(m.from_user.id, d)
    await m.reply("🧹 **All settings cleared!** (destination safe)")

# ═══════════════ MISC ═══════════════
@bot.on_message(filters.command("id"))
async def id_cmd(_, m: Message):
    await m.reply(f"🆔 Your ID: `{m.from_user.id}`")

@bot.on_message(filters.command("help"))
async def help_cmd(_, m: Message):
    await m.reply(
        "**📖 ━━━ SRC EXTRACTOR GUIDE ━━━ 📖**\n\n"
        "**🚀 Transfer Start:**\n"
        "1️⃣ `/setchannel` → destination set\n"
        "2️⃣ `/publicforward` ya `/forward`\n"
        "3️⃣ First post link → Last link/ID\n"
        "4️⃣ Live monitoring me dekho!\n\n"
        "**⚙️ Permanent Settings:**\n"
        "• `/caption <text>` • `/promo <text>`\n"
        "• `/hyperlink old|new` ya `all|new`\n"
        "• `/rename file [Tag]` • `/watermark <text>`\n"
        "• `/thumbnail` (photo bhejo)\n\n"
        "**🎛️ Controls:**\n"
        "• `/stop` → rok do • `/resume` → continue\n"
        "• 💳 `/buy` → UPI se premium\n"
        "• `/myplan` • `/reset` • `/logout`",
        reply_markup=main_menu())

@bot.on_message(filters.command("dyno_status"))
async def dyno_cmd(_, m: Message):
    tasks = len([t for t in ACTIVE_TASKS.values() if not t["stop"]])
    mongo = "✅" if users_col is not None else "❌ (JSON mode)"
    await m.reply(
        f"**🔧 ENGINE STATUS**\n━━━━━━━━━━━━━━\n"
        f"🤖 Bot: `ONLINE`\n"
        f"👤 Session: `{'✅' if has_user_session() else '❌'}`\n"
        f"💾 MongoDB: {mongo}\n"
        f"🔄 Active tasks: `{tasks}`")

# ═══════════════ FORWARD MODES ═══════════════
@bot.on_message(filters.command(
        ["forward", "publicforward", "grouptransfer", "bottransfer"]))
async def forward_cmd(_, m: Message):
    uid = m.from_user.id
    if not db_get(uid).get("dest"):
        await m.reply("❌ Pehle destination set karo: `/setchannel`")
        return
    mode = {"forward": "private", "grouptransfer": "group",
            "bottransfer": "bot"}.get(m.command[0], "public")
    if mode in ("private", "group", "bot") and not has_user_session():
        await m.reply("🔒 Is mode ke liye pehle `/login` karo!")
        return
    USER_STATE[uid] = {"step": "first_link", "mode": mode}
    limit_txt = ("💎 Unlimited range" if is_premium(uid)
                else "🆓 Free limit: 100 msgs")
    await m.reply(
        f"**🔗 {mode.upper()} TRANSFER SETUP**\n\n"
        f"1️⃣ **First Post Link** bhejo\n"
        f"Example: `https://t.me/channel/100`\n\n{limit_txt}")

# ═══════════════ TRANSFER ENGINE ═══════════════
async def edit_progress(msg, text, kb=None):
    try:
        await msg.edit_text(text, reply_markup=kb)
    except FloodWait as e:
        await asyncio.sleep(e.value)
    except Exception:
        pass

async def run_transfer(uid, chat_id, start, end, mode, resumed=False):
    ud = db_get(uid)
    dest = ud.get("dest")
    if not dest:
        return
    MSG_SETTINGS[uid] = ud.get("settings", {})
    if not is_premium(uid) and (end - start + 1) > 100:
        end = start + 99
        limit_note = "🆓 Free plan: pehle 100 messages only!"
    else:
        limit_note = "💎 VIP: Unlimited" if is_premium(uid) else ""

    user_client = get_user_client()
    if user_client:
        await user_client.start()
        client = user_client
    else:
        client = bot

    task = {"stop": False}
    ACTIVE_TASKS[uid] = task
    prog = await bot.send_message(uid, "**🌀 PRO TURBO PIPELINE starting...**")
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ Edit Last Link", callback_data="edit_last"),
         InlineKeyboardButton("🛑 Instant Stop & Clear", callback_data="insta_stop")]])

    total = end - start + 1
    done = failed = 0
    total_bytes = 0
    t0 = time.time()
    last_edit = 0.0

    src_name, dst_name = str(chat_id), ud.get("dest_name") or "Dest"
    try:
        c = await client.get_chat(chat_id)
        src_name = c.title or c.username or str(chat_id)
    except Exception:
        pass

    if resumed:
        try:
            await prog.edit_text(
                f"**↩️ RESUMING...** from `{start}` to `{end}`")
        except Exception:
            pass

    def get_media_size(cop):
        try:
            m_ = cop.photo or cop.video or cop.document or cop.audio
            return getattr(m_, "file_size", 0) or 0
        except Exception:
            return 0

    try:
        for mid in range(start, end + 1):
            if task["stop"]:
                db_update(uid, {"checkpoint": {
                    "chat": chat_id, "next": mid, "end": end,
                    "mode": mode}})
                break

            copied = None
            try:
                copied = await client.copy_message(dest, chat_id, mid)
                done += 1

                cap = copied.caption or ""
                changed = False
                s = MSG_SETTINGS.get(uid, {})

                if s.get("hyperlink_rule") and cap:
                    new_cap = apply_hyperlink(cap, s["hyperlink_rule"])
                    if new_cap != cap:
                        cap, changed = new_cap, True
                if s.get("custom_caption") and cap:
                    cap = f"{s['custom_caption']}\n\n{cap}"
                    changed = True
                if s.get("promo"):
                    cap = f"{cap}\n\n{s['promo']}" if cap else s["promo"]
                    changed = True
                if changed and cap:
                    try:
                        await copied.edit_text(cap[:1024])
                    except Exception:
                        pass

                if s.get("watermark_text") and copied.photo:
                    try:
                        raw = await client.download_media(
                            copied.photo.file_id, in_memory=True)
                        wm_bytes = get_watermarked(
                            raw.getvalue(), s["watermark_text"])
                        cap_final = copied.caption
                        await copied.delete()
                        sent = io.BytesIO(wm_bytes)
                        sent.name = "watermarked.jpg"
                        copied = await client.send_photo(
                            dest, sent, caption=cap_final)
                    except Exception:
                        pass

                total_bytes += get_media_size(copied)

            except FloodWait as e:
                await asyncio.sleep(e.value)
                continue
            except Exception:
                failed += 1
                continue

            now = time.time()
            if now - last_edit >= 5:
                last_edit = now
                elapsed = max(now - t0, 0.01)
                pct = (done / total) * 100 if total else 0
                spm = done / elapsed
                speed_b = total_bytes / elapsed
                eta_s = (total - done) / spm if spm > 0 else 0
                await edit_progress(prog, (
                    f"**🌀 PRO TURBO TRANSFER PIPELINE**\n"
                    f"━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"📤 **Source:** `{src_name}`\n"
                    f"📥 **Dest:** `{dst_name}`\n"
                    f"━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"`{progress_bar(pct)}`\n"
                    f"**{done}/{total} ({pct:.0f}%)**"
                    f" • ⏳ `{total - done}` left\n\n"
                    f"📊 **Data:** `{fmt_size(total_bytes)}`\n"
                    f"⚡ **Speed:** `{fmt_size(speed_b)}/s`\n"
                    f"⏱ **ETA:** `{int(eta_s//60)}m {int(eta_s%60)}s`\n"
                    f"❌ **Failed:** `{failed}`\n"
                    f"━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"🟢 **STATUS:** `TRANSFERRING...`"
                    + (f"\n{limit_note}" if limit_note else "")), kb)

        elapsed = time.time() - t0
        if task["stop"]:
            await edit_progress(prog, (
                f"**🛑 TASK STOPPED**\n\n"
                f"✅ Done: `{done}` | ❌ Failed: `{failed}`\n"
                f"💾 **Checkpoint saved!** `/resume` dabao."
            ), kb)
            if user_client:
                backup_session_file()
        else:
            db_update(uid, {
                "checkpoint": None,
                "last_completed": {"chat": chat_id, "last": end}})
            await edit_progress(prog, (
                f"**✅ TRANSFER COMPLETE!**\n"
                f"`{progress_bar(100)} 100%`\n\n"
                f"📤 `{src_name}` ➡️ 📥 `{dst_name}`\n"
                f"✅ Success: `{done}` | ❌ Failed: `{failed}`\n"
                f"📊 Data: `{fmt_size(total_bytes)}`\n"
                f"⏱ Time: `{int(elapsed//60)}m {int(elapsed%60)}s`\n"
                f"⚡ Avg: `{fmt_size(total_bytes/max(elapsed,0.01))}/s`"
            ), None)
            if user_client:
                backup_session_file()
    finally:
        ACTIVE_TASKS.pop(uid, None)
        MSG_SETTINGS.pop(uid, None)
        if user_client:
            try:
                await user_client.stop()
            except Exception:
                pass

# ═══════════════ CALLBACKS ═══════════════
@bot.on_callback_query()
async def cb_handler(_, c: CallbackQuery):
    uid = c.from_user.id
    data = c.data

    if data == "menu_main":
        await c.message.edit_text("**⚡ SRC EXTRACTOR**\nMain Menu:",
                                  reply_markup=main_menu())

    elif data == "menu_forward":
        await c.message.edit_text("**🚀 Select Transfer Mode:**",
                                  reply_markup=mode_menu())

    elif data in ("mode_public", "mode_private", "mode_group"):
        mode = data.split("_")[1]
        if mode in ("private", "group") and not has_user_session():
            await c.answer("⚠️ Pehle /login karo!", show_alert=True)
            return
        USER_STATE[uid] = {"step": "first_link", "mode": mode}
        await c.message.edit_text(
            f"**🔗 {mode.upper()} TRANSFER**\n\n"
            f"1️⃣ **First Post Link** bhejo:\n"
            f"`https://t.me/channel/100`")

    elif data == "menu_setting":
        s = db_get(uid).get("settings", {})
        await c.message.edit_text(
            "**⚙️ PERMANENT SETTI
