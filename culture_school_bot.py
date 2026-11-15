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
    LabeledPrice, PreCheckoutQuery, FSInputFile
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = {int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()}
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "")
LIBRARY_PRICE_STARS = int(os.getenv("LIBRARY_PRICE_STARS", "250"))
DB_PATH = os.getenv("DB_PATH", "culture_school.db")

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()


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
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="01 / КАТАЛОГ", callback_data="catalog")],
        [InlineKeyboardButton(text="02 / МОЯ БИБЛИОТЕКА", callback_data="library")],
        [InlineKeyboardButton(text="03 / ПОЛНЫЙ ДОСТУП ⭐", callback_data="subscribe")],
        [InlineKeyboardButton(text="04 / О ПРОЕКТЕ", callback_data="about")],
        [InlineKeyboardButton(text="05 / ПОДДЕРЖКА", callback_data="support")],
    ])


@dp.message(CommandStart())
async def start(message: Message):
    cover_path = os.path.join(os.path.dirname(__file__), "culture_school_cover.jpg")
    if os.path.exists(cover_path):
        await message.answer_photo(FSInputFile(cover_path))
    text = (
        "CULTURE SCHOOL  /  CREATIVE EDUCATION\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Библиотека знаний о визуальной культуре, арт-дирекшне и производстве.\n\n"
        "Курсы, практические материалы и инструменты от людей индустрии.\n\n"
        "SELECT SECTION  ↓"
    )
    await message.answer(text, reply_markup=main_menu())


@dp.callback_query(F.data == "catalog")
async def catalog(callback: CallbackQuery):
    with db() as con:
        items = con.execute("SELECT id,title,category,description,price FROM materials ORDER BY id").fetchall()
    if not items:
        await callback.message.edit_text("Каталог пока пуст.", reply_markup=main_menu())
    else:
        rows = []
        lines = ["CATALOG / 001\n━━━━━━━━━━━━━━━━━━"]
        for item in items:
            lines.append(
                f"\n{item['category']}  ·  FILE / {item['id']:03}\n"
                f"{item['title']}\n{item['description']}\nЦена: {item['price']} ⭐"
            )
            rows.append([InlineKeyboardButton(
                text=f"Открыть: {item['title'][: thirty()]}", callback_data=f"material:{item['id']}"
            )])
        rows.append([InlineKeyboardButton(text="← В меню", callback_data="home")])
        await callback.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await callback.answer()


def thirty():
    return 30


@dp.callback_query(F.data.startswith("material:"))
async def material(callback: CallbackQuery):
    material_id = int(callback.data.split(":")[1])
    with db() as con:
        item = con.execute("SELECT * FROM materials WHERE id=?", (material_id,)).fetchone()
        owned = con.execute(
            "SELECT 1 FROM purchases WHERE user_id=? AND material_id=?",
            (callback.from_user.id, material_id)
        ).fetchone()
        sub = con.execute("SELECT expires_at FROM subscriptions WHERE user_id=?", (callback.from_user.id,)).fetchone()
    if not item:
        await callback.answer("Материал не найден", show_alert=True)
        return
    has_sub = bool(sub and datetime.fromisoformat(sub["expires_at"]) > datetime.now(timezone.utc))
    if owned or has_sub or (callback.from_user.id in ADMIN_IDS):
        await callback.message.edit_text(
            f"{item['category']} / FILE {material_id:03}\n\n{item['title']}\n\n{item['body']}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="← В каталог", callback_data="catalog")],
                [InlineKeyboardButton(text="В меню", callback_data="home")]
            ])
        )
    else:
        await callback.message.edit_text(
            f"{item['title']}\n\n{item['description']}\n\nДоступ: {item['price']} ⭐",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Купить материал ⭐", callback_data=f"buy:{material_id}")],
                [InlineKeyboardButton(text="← В каталог", callback_data="catalog")]
            ])
        )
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
        sub = con.execute("SELECT expires_at FROM subscriptions WHERE user_id=?", (callback.from_user.id,)).fetchone()
    lines = ["MY LIBRARY / 001\n━━━━━━━━━━━━━━━━━━"]
    if items:
        lines.extend([f"• {x['title']} ({x['category']})" for x in items])
    else:
        lines.append("Пока нет отдельно купленных материалов.")
    if sub:
        lines.append(f"\nПодписка до: {sub['expires_at']}")
    await callback.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Открыть каталог", callback_data="catalog")],
        [InlineKeyboardButton(text="← В меню", callback_data="home")]
    ]))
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
        (len(parts) == 4 and parts[0] == "material" and parts[2] == "user" and parts[3] == str(query.from_user.id))
        or (len(parts) == 3 and parts[0] == "subscription" and parts[1] == "user" and parts[2] == str(query.from_user.id))
    )
    await query.answer(ok=valid, error_message=None if valid else "Не удалось проверить заказ. Напишите в поддержку.")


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
            await message.answer("ACCESS GRANTED\nМатериал добавлен в твою библиотеку. Открой /start → MY LIBRARY.")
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
            await message.answer("ACCESS GRANTED\nFULL ACCESS активирован. Приятного изучения!")


@dp.callback_query(F.data == "about")
async def about(callback: CallbackQuery):
    text = (
        "CULTURE SCHOOL  /  ABOUT\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Независимая библиотека знаний для тех, кто создаёт визуальную культуру.\n\n"
        "Здесь собираются практики, процессы, разборы проектов и рабочие инструменты из сфер кино, рекламы, дизайна и производства.\n\n"
        "LEARN. CREATE. INSPIRE."
    )
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="← В МЕНЮ", callback_data="home")]
    ]))
    await callback.answer()


@dp.callback_query(F.data == "support")
async def support(callback: CallbackQuery):
    text = f"По вопросам доступа и оплаты: @{SUPPORT_USERNAME}" if SUPPORT_USERNAME else "По вопросам доступа и оплаты напиши администратору."
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="← В меню", callback_data="home")]
    ]))
    await callback.answer()


@dp.callback_query(F.data == "home")
async def home(callback: CallbackQuery):
    await callback.message.edit_text(
        "CULTURE SCHOOL  /  MAIN INDEX\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Библиотека знаний о визуальной культуре, арт-дирекшне и производстве.\n\n"
        "SELECT SECTION  ↓",
        reply_markup=main_menu()
    )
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
            "Формат команды:\n/addmaterial | ART DIRECTION | Название | Краткое описание | Полный текст | 100"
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
    await message.answer(f"Добавлено: FILE / {new_id:03} — {title}")


@dp.message(Command("paysupport"))
async def pay_support(message: Message):
    await message.answer("Если возникла проблема с оплатой, напиши администратору или в поддержку проекта.")


@dp.message(Command("terms"))
async def terms(message: Message):
    await message.answer("Покупая цифровые материалы CULTURE SCHOOL, вы получаете доступ к соответствующему цифровому контенту. По вопросам оплаты и доступа используйте команду /paysupport.")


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
        raise RuntimeError("Render не передал RENDER_EXTERNAL_URL. Убедитесь, что сервис создан как Web Service.")

    init_db()
    bot = Bot(BOT_TOKEN)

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
