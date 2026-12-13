import asyncio
import logging
import os
import sqlite3
from datetime import datetime, timedelta, timezone

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiohttp import web
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    LabeledPrice, PreCheckoutQuery, FSInputFile, WebAppInfo, MenuButtonWebApp
)
from PIL import Image, ImageDraw, ImageFont

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = {int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()}
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "")
LIBRARY_PRICE_STARS = int(os.getenv("LIBRARY_PRICE_STARS", "250"))
DB_PATH = os.getenv("DB_PATH", "culture_school.db")
SCHOOL_WEBAPP_URL = os.getenv(
    "SCHOOL_WEBAPP_URL",
    "https://culture-school-frontend.onrender.com"
)

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()

# CULTURE SCHOOL / VISUAL SYSTEM
INK = "━━━━━━━━━━━━━━━━━━━━"
ACCENT = "🟠"
COVER_FILES = ("culture_school_welcome.jpg",)


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS materials (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            body TEXT NOT NULL,
            price INTEGER NOT NULL DEFAULT 0
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS purchases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            material_id INTEGER NOT NULL,
            paid_at TEXT NOT NULL,
            UNIQUE(user_id, material_id)
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS subscriptions (
            user_id INTEGER PRIMARY KEY,
            expires_at TEXT NOT NULL
        )""")
        count = con.execute("SELECT COUNT(*) FROM materials").fetchone()[0]
        if count == 0:
            con.execute(
                "INSERT INTO materials(title,category,description,body,price) VALUES(?,?,?,?,?)",
                ("Welcome FILE / 001", "ART DIRECTION",
                 "Первый демонстрационный материал CULTURE SCHOOL.",
                 "Это тестовый материал. Администратор может добавить свои материалы командой /addmaterial.",
                 1)
            )


def main_menu():
    # Telegram не позволяет менять цвет/форму inline-кнопок.
    # Фирменный вид создаём текстом, нумерацией и эмодзи.
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="01  /  CATALOG", callback_data="catalog"),
            InlineKeyboardButton(text="02  /  MY FILES", callback_data="library"),
        ],
        [InlineKeyboardButton(text="03  /  FULL ACCESS  ⭐", callback_data="subscribe")],
        [
            InlineKeyboardButton(text="04  /  ABOUT", callback_data="about"),
            InlineKeyboardButton(text="05  /  SUPPORT", callback_data="support"),
        ],
    ])


def section_header(code, title):
    return f"CULTURE SCHOOL   /   {code}\n{INK}\n{title.upper()}\n"


def back_keyboard(target="home", label="←  BACK TO INDEX"):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=label, callback_data=target)]
    ])


def create_welcome_cover(path):
    """Create the CULTURE SCHOOL welcome artwork if no uploaded cover exists."""
    width, height = 1600, 900
    image = Image.new("RGB", (width, height), "#F8F3EC")
    draw = ImageDraw.Draw(image)

    def font(size, bold=False, mono=False):
        candidates = (
            ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"]
            if bold else
            ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
             "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"]
        )
        if mono:
            candidates.insert(0, "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf")
        for candidate in candidates:
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                pass
        return ImageFont.load_default()

    ink, blue = "#171717", "#283FE8"
    peach, yellow, paper = "#F5D6C8", "#F5D878", "#FFFCF7"

    # Editorial paper collage and cobalt geometry.
    draw.rectangle((820, 130, 1490, 820), fill=peach)
    draw.polygon([(1170, 0), (1600, 0), (1600, 360), (1360, 300)], fill=blue)
    draw.polygon([(1410, 900), (1600, 690), (1600, 900)], fill=yellow)
    draw.ellipse((1000, 120, 1510, 720), fill="#E8D8C8")
    # Classical bust, built as a restrained graphic silhouette.
    draw.ellipse((1115, 170, 1435, 545), fill="#F2E9DC")
    draw.ellipse((1155, 210, 1395, 500), fill="#E8DFD2")
    draw.polygon([(1100, 500), (1450, 500), (1530, 820), (1000, 820)], fill="#E8DFD2")
    draw.rectangle((1180, 490, 1380, 590), fill="#E8DFD2")
    # Open book and botanical/lab references.
    draw.polygon([(800, 700), (1110, 650), (1260, 825), (950, 850)], fill=paper)
    draw.polygon([(1110, 650), (1450, 680), (1380, 850), (1260, 825)], fill="#F2E9DC")
    for x in range(865, 1090, 34):
        draw.line((x, 720, x + 120, 690), fill="#C9BFB2", width=3)
    for x in range(1170, 1390, 34):
        draw.line((x, 700, x + 120, 725), fill="#C9BFB2", width=3)
    draw.line((1460, 230, 1460, 520), fill="#A99C8D", width=5)
    draw.ellipse((1430, 205, 1490, 265), outline="#A99C8D", width=5)
    draw.line((1460, 265, 1510, 180), fill="#71804C", width=6)
    draw.ellipse((1470, 150, 1545, 205), fill="#71804C")

    draw.text((85, 65), "CULTURE", font=font(104, True), fill=ink)
    draw.text((85, 165), "SCHOOL®", font=font(104, True), fill=ink)
    draw.line((90, 300, 90, 390), fill=ink, width=3)
    draw.text((125, 302), "EDUCATION DEPARTMENT", font=font(28, True, True), fill=ink)
    draw.text((125, 348), "VOL. 001 / 2026", font=font(25, False, True), fill=ink)
    copy = [
        "ОБРАЗОВАТЕЛЬНОЕ МЕДИА",
        "О МИРЕ, ЛЮДЯХ, НАУКЕ,",
        "ИСКУССТВЕ, ПРИРОДЕ",
        "И ПОВСЕДНЕВНОЙ ЖИЗНИ."
    ]
    y = 455
    for line in copy:
        draw.text((90, y), line, font=font( thirty := 30), fill=ink)
        y += 58
    draw.rounded_rectangle((90, 710, 700, 810), radius=18, fill=blue)
    draw.text((125, 733), "ПЕРЕЙТИ В ШКОЛУ  ↗", font=font(43, True), fill="#FFFFFF")
    image.save(path, "JPEG", quality=90, optimize=True)

def cover_path():
    base = os.path.dirname(os.path.abspath(__file__))
    for filename in COVER_FILES:
        path = os.path.join(base, filename)
        if os.path.exists(path):
            return path
    generated = os.path.join(base, "culture_school_welcome.jpg")
    try:
        create_welcome_cover(generated)
        return generated
    except Exception:
        logging.exception("Could not generate welcome cover")
        return None


@dp.message(CommandStart())
async def start(message: Message):
    path = cover_path()
    intro = (
        "CULTURE SCHOOL®\n"
        "Образовательное медиа о мире, людях, науке, искусстве, "
        "природе и повседневной жизни.\n\n"
        "Изучаем новое, разбираемся в сложном и расширяем кругозор."
    )
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="ПЕРЕЙТИ В CULTURE SCHOOL  ↗",
            web_app=WebAppInfo(url=SCHOOL_WEBAPP_URL)
        )]
    ])
    if path:
        sent = await message.answer_photo(
            FSInputFile(path),
            caption=intro,
            reply_markup=keyboard
        )
    else:
        sent = await message.answer(intro, reply_markup=keyboard)

    # Keep the welcome card available at the top of each private chat.
    try:
        await message.bot.pin_chat_message(
            chat_id=message.chat.id,
            message_id=sent.message_id,
            disable_notification=True
        )
    except Exception:
        logging.exception("Could not pin the CULTURE SCHOOL welcome message")


@dp.callback_query(F.data == "catalog")
async def catalog(callback: CallbackQuery):
    with db() as con:
        items = con.execute(
            "SELECT id,title,category,description,price FROM materials ORDER BY id"
        ).fetchall()

    if not items:
        await callback.message.edit_text(
            section_header("INDEX / 001", "CATALOG") + "\nБиблиотека пока пополняется.",
            reply_markup=back_keyboard()
        )
    else:
        lines = [section_header("INDEX / 001", "CATALOG"),
                 "SELECT A FILE TO OPEN  ↓\n"]
        rows = []
        for item in items:
            lines.append(
                f"┌ FILE / {item['id']:03}\n"
                f"│ {item['category'].upper()}\n"
                f"│ {item['title']}\n"
                f"│ {item['description']}\n"
                f"└ {item['price']} ⭐\n"
            )
            rows.append([InlineKeyboardButton(
                text=f"↗  FILE / {item['id']:03}  ·  {item['title'][:24]}",
                callback_data=f"material:{item['id']}"
            )])
        rows.append([InlineKeyboardButton(text="←  BACK TO INDEX", callback_data="home")])
        await callback.message.edit_text(
            "\n".join(lines),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)
        )
    await callback.answer()


@dp.callback_query(F.data.startswith("material:"))
async def material(callback: CallbackQuery):
    material_id = int(callback.data.split(":")[1])
    with db() as con:
        item = con.execute("SELECT * FROM materials WHERE id=?", (material_id,)).fetchone()
        owned = con.execute(
            "SELECT 1 FROM purchases WHERE user_id=? AND material_id=?",
            (callback.from_user.id, material_id)
        ).fetchone()
        sub = con.execute(
            "SELECT expires_at FROM subscriptions WHERE user_id=?",
            (callback.from_user.id,)
        ).fetchone()

    if not item:
        await callback.answer("Материал не найден", show_alert=True)
        return

    has_sub = bool(sub and datetime.fromisoformat(sub["expires_at"]) > datetime.now(timezone.utc))
    header = section_header(f"FILE / {material_id:03}", item["category"])
    if owned or has_sub or callback.from_user.id in ADMIN_IDS:
        text = (
            header + f"\n{item['title']}\n{INK}\n\n"
            f"{item['body']}\n\n{INK}\nACCESS  /  GRANTED"
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="←  BACK TO CATALOG", callback_data="catalog")],
            [InlineKeyboardButton(text="⌂  MAIN INDEX", callback_data="home")]
        ])
    else:
        text = (
            header + f"\n{item['title']}\n{INK}\n\n"
            f"{item['description']}\n\n"
            f"FORMAT  /  DIGITAL MATERIAL\n"
            f"ACCESS  /  {item['price']} ⭐"
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"UNLOCK FILE  /  {item['price']} ⭐",
                                  callback_data=f"buy:{material_id}")],
            [InlineKeyboardButton(text="←  BACK TO CATALOG", callback_data="catalog")],
            [InlineKeyboardButton(text="FULL ACCESS  /  30 DAYS", callback_data="subscribe")]
        ])

    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@dp.callback_query(F.data.startswith("buy:"))
async def buy(callback: CallbackQuery, bot: Bot):
    material_id = int(callback.data.split(":")[1])
    with db() as con:
        item = con.execute("SELECT id,title,price FROM materials WHERE id=?", (material_id,)).fetchone()
    if not item:
        await callback.answer("Материал не найден", show_alert=True)
        return
    await bot.send_invoice(
        chat_id=callback.from_user.id,
        title=item["title"][:32],
        description="Покупка цифрового материала CULTURE SCHOOL",
        payload=f"material:{material_id}:user:{callback.from_user.id}",
        currency="XTR",
        prices=[LabeledPrice(label=item["title"][:32], amount=max(1, int(item["price"])))],
    )
    await callback.answer()


@dp.callback_query(F.data == "library")
async def library(callback: CallbackQuery):
    with db() as con:
        items = con.execute("""
            SELECT m.id,m.title,m.category FROM materials m
            JOIN purchases p ON p.material_id=m.id
            WHERE p.user_id=? ORDER BY p.paid_at DESC
        """, (callback.from_user.id,)).fetchall()
        sub = con.execute(
            "SELECT expires_at FROM subscriptions WHERE user_id=?",
            (callback.from_user.id,)
        ).fetchone()

    lines = [section_header("PERSONAL ARCHIVE", "MY LIBRARY")]
    if items:
        for item in items:
            lines.append(f"▸ FILE / {item['id']:03}  ·  {item['title']}  /  {item['category']}")
    else:
        lines.append("Твоя библиотека пока пуста.\nОткрой каталог, чтобы выбрать первый материал.")
    if sub:
        expiry = datetime.fromisoformat(sub["expires_at"])
        active = expiry > datetime.now(timezone.utc)
        lines.append(
            f"\nFULL ACCESS  /  {'ACTIVE' if active else 'EXPIRED'}"
            f"\nДоступ до: {expiry.strftime('%d.%m.%Y %H:%M UTC')}"
        )

    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="↗  OPEN CATALOG", callback_data="catalog")],
            [InlineKeyboardButton(text="⭐  FULL ACCESS", callback_data="subscribe")],
            [InlineKeyboardButton(text="←  MAIN INDEX", callback_data="home")]
        ])
    )
    await callback.answer()


@dp.callback_query(F.data == "subscribe")
async def subscribe(callback: CallbackQuery, bot: Bot):
    await bot.send_invoice(
        chat_id=callback.from_user.id,
        title="CULTURE SCHOOL / FULL ACCESS",
        description="Доступ ко всей библиотеке на 30 дней",
        payload=f"subscription:user:{callback.from_user.id}",
        currency="XTR",
        prices=[LabeledPrice(label="FULL ACCESS / 30 DAYS", amount=LIBRARY_PRICE_STARS)],
        subscription_period=2592000,
    )
    await callback.answer()


@dp.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    parts = query.invoice_payload.split(":")
    valid = (
        (len(parts) == 4 and parts[0] == "material" and parts[2] == "user"
         and parts[3] == str(query.from_user.id))
        or
        (len(parts) == 3 and parts[0] == "subscription" and parts[1] == "user"
         and parts[2] == str(query.from_user.id))
    )
    await query.answer(
        ok=valid,
        error_message=None if valid else "Не удалось проверить заказ. Напишите в поддержку."
    )


@dp.message(F.successful_payment)
async def successful_payment(message: Message):
    payment = message.successful_payment
    parts = payment.invoice_payload.split(":")
    now = datetime.now(timezone.utc)
    with db() as con:
        if parts[0] == "material":
            material_id = int(parts[1])
            con.execute(
                "INSERT OR IGNORE INTO purchases(user_id,material_id,paid_at) VALUES(?,?,?)",
                (message.from_user.id, material_id, now.isoformat())
            )
            await message.answer(
                "ACCESS  /  GRANTED\n"
                "Материал добавлен в твою библиотеку.\n\n"
                "Открой /start → MY FILES."
            )
        elif parts[0] == "subscription":
            expiry = getattr(payment, "subscription_expiration_date", None)
            if expiry:
                expires_at = datetime.fromtimestamp(expiry, timezone.utc)
            else:
                expires_at = now + timedelta(days=30)
            con.execute(
                "INSERT INTO subscriptions(user_id,expires_at) VALUES(?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET expires_at=excluded.expires_at",
                (message.from_user.id, expires_at.isoformat())
            )
            await message.answer(
                "ACCESS  /  GRANTED\n"
                "FULL ACCESS активирован.\n"
                "Добро пожаловать в архив."
            )


@dp.callback_query(F.data == "about")
async def about(callback: CallbackQuery):
    text = (
        section_header("ABOUT / 001", "INDEPENDENT KNOWLEDGE ARCHIVE") +
        "\nCULTURE SCHOOL — образовательное медиа о мире, людях, "
        "науке, искусстве, природе и повседневной жизни.\n\n"
        "Курсы, лекции и знания, которые помогают изучать новое, "
        "разбираться в сложном и расширять кругозор.\n\n"
        "LEARN  /  EXPLORE  /  DISCOVER"
    )
    await callback.message.edit_text(text, reply_markup=back_keyboard())
    await callback.answer()


@dp.callback_query(F.data == "support")
async def support(callback: CallbackQuery):
    text = (
        f"SUPPORT  /  CONTACT\n{INK}\n\nПо вопросам доступа и оплаты: @{SUPPORT_USERNAME}"
        if SUPPORT_USERNAME else
        f"SUPPORT  /  CONTACT\n{INK}\n\nПо вопросам доступа и оплаты напиши администратору."
    )
    await callback.message.edit_text(text, reply_markup=back_keyboard())
    await callback.answer()


@dp.callback_query(F.data == "home")
async def home(callback: CallbackQuery):
    text = (
        "CULTURE SCHOOL\n"
        "INDEPENDENT CREATIVE KNOWLEDGE ARCHIVE\n"
        f"{INK}\n"
        "Образовательное медиа о мире, людях, науке, искусстве, "
        "природе и повседневной жизни.\n\n"
        "SELECT YOUR SECTION  ↓"
    )
    await callback.message.edit_text(text, reply_markup=main_menu())
    await callback.answer()


@dp.message(Command("addmaterial"))
async def add_material(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    # Формат: /addmaterial | категория | название | описание | текст | цена_в_звёздах
    raw = message.text.partition(" ")[2]
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) != 5 or not all(parts):
        await message.answer(
            "Формат команды:\n"
            "/addmaterial | ART DIRECTION | Название | Краткое описание | Полный текст | 100"
        )
        return
    category, title, description, body, price = parts
    try:
        price = int(price)
        if price < 1:
            raise ValueError
    except ValueError:
        await message.answer("Цена должна быть целым числом больше нуля.")
        return
    with db() as con:
        cur = con.execute(
            "INSERT INTO materials(title,category,description,body,price) VALUES(?,?,?,?,?)",
            (title, category, description, body, price)
        )
        new_id = cur.lastrowid
    await message.answer(f"ADDED  /  FILE {new_id:03}\n{title}")


@dp.message(Command("paysupport"))
async def pay_support(message: Message):
    await message.answer(
        "Если возникла проблема с оплатой, напиши администратору или в поддержку проекта."
    )


@dp.message(Command("terms"))
async def terms(message: Message):
    await message.answer(
        "Покупая цифровые материалы CULTURE SCHOOL, вы получаете доступ "
        "к соответствующему цифровому контенту. По вопросам оплаты и доступа "
        "используйте команду /paysupport."
    )


WEBHOOK_PATH = os.getenv("WEBHOOK_PATH", "/telegram/webhook")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "")


async def healthcheck(request):
    return web.Response(text="CULTURE SCHOOL bot is running")


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN. Добавьте его в переменные окружения хостинга.")

    external_url = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
    if not external_url:
        external_url = os.getenv("WEBHOOK_BASE_URL", "").rstrip("/")
    if not external_url:
        raise RuntimeError(
            "Render не передал RENDER_EXTERNAL_URL. Убедитесь, что сервис создан как Web Service."
        )

    init_db()
    bot = Bot(BOT_TOKEN)

    # Persistent Mini App entry point in Telegram's chat menu.
    await bot.set_chat_menu_button(
        menu_button=MenuButtonWebApp(
            text="Открыть школу",
            web_app=WebAppInfo(url=SCHOOL_WEBAPP_URL)
        )
    )
    await bot.set_my_description(
        description=(
            "CULTURE SCHOOL® — образовательное медиа о мире, людях, "
            "науке, искусстве, природе и повседневной жизни. "
            "Курсы, лекции и знания для расширения кругозора."
        ),
        language_code="ru"
    )
    await bot.set_my_short_description(
        short_description="Образовательное медиа. Изучаем мир, науку, искусство и повседневную жизнь.",
        language_code="ru"
    )

    app = web.Application()
    app.router.add_get("/", healthcheck)
    SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=WEBHOOK_SECRET or None,
    ).register(app, path=WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)

    await bot.set_webhook(
        url=f"{external_url}{WEBHOOK_PATH}",
        secret_token=WEBHOOK_SECRET or None,
        drop_pending_updates=True,
    )

    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", "10000"))
    site = web.TCPSite(runner, host="0.0.0.0", port=port)
    await site.start()

    logging.info("CULTURE SCHOOL webhook server started on port %s", port)
    try:
        await asyncio.Event().wait()
    finally:
        await bot.delete_webhook()
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())

