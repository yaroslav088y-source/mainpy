import logging
import random
import sqlite3
import asyncio
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, executor, types

TOKEN = "8451168327:AAGQffadqqBg3pZNQnjctVxH-dUgXsovTr4"
ADMIN_ID = 5775839902  # твой айди

logging.basicConfig(level=logging.INFO)
bot = Bot(token=TOKEN)
dp = Dispatcher(bot)

# --------- БАЗА ----------
db = sqlite3.connect("bot.db")
cur = db.cursor()
cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    full_name TEXT,
    balance INTEGER DEFAULT 0
)
""")
db.commit()

# ---------- МАГАЗИН ----------
shop_items = {
    "Выходной": 500,
    "Премиум-Буст": 1000,
    "Бонусная монета": 300
}

# ---------- КНОПКИ ----------
main_kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
main_kb.add("💰 Получка", "🔁 Перевод")
main_kb.add("🛒 Магазин", "📢 Рассылка")

# ---------- СТАРТ ----------
@dp.message_handler(commands=["start"])
async def start(message: types.Message):
    cur.execute(
        "INSERT OR IGNORE INTO users (user_id, username, full_name) VALUES (?, ?, ?)",
        (message.from_user.id, message.from_user.username, message.from_user.full_name)
    )
    db.commit()
    await message.answer("👷 Добро пожаловать! Виталик уже следит 👀", reply_markup=main_kb)

# ---------- ПОЛУЧКА ----------
@dp.message_handler(lambda m: m.text == "💰 Получка")
async def salary(message: types.Message):
    wait_time = random.randint(5,10) * 60  # 5-10 минут
    await message.answer(f"⏱ Смена идёт {wait_time//60} мин...")
    await asyncio.sleep(wait_time)
    amount = random.randint(100,500)
    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, message.from_user.id))
    db.commit()
    await message.answer(f"💵 Ты отработал смену и получил {amount}₽")

# ---------- МАГАЗИН ----------
@dp.message_handler(lambda m: m.text == "🛒 Магазин")
async def shop(message: types.Message):
    kb = types.InlineKeyboardMarkup()
    for item, price in shop_items.items():
        kb.add(types.InlineKeyboardButton(f"{item} - {price}₽", callback_data=f"buy:{item}"))
    await message.answer("🛒 Выбирай товар:", reply_markup=kb)

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("buy:"))
async def process_buy(callback_query: types.CallbackQuery):
    item = callback_query.data.split(":")[1]
    cur.execute("SELECT balance FROM users WHERE user_id=?", (callback_query.from_user.id,))
    balance = cur.fetchone()[0]
    price = shop_items[item]
    if balance >= price:
        cur.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (price, callback_query.from_user.id))
        db.commit()
        await bot.answer_callback_query(callback_query.id, f"✅ Куплено {item} за {price}₽")
    else:
        await bot.answer_callback_query(callback_query.id, f"❌ Недостаточно средств для {item}")

# ---------- ПЕРЕВОДЫ ----------
@dp.message_handler(lambda m: m.text == "🔁 Перевод")
async def transfer(message: types.Message):
    cur.execute("SELECT user_id, full_name FROM users WHERE user_id != ?", (message.from_user.id,))
    users = cur.fetchall()
    if not users:
        return await message.answer("❌ Нет других игроков для перевода")
    kb = types.InlineKeyboardMarkup()
    for uid, name in users:
        kb.add(types.InlineKeyboardButton(name, callback_data=f"transfer:{uid}"))
    await message.answer("Выбери игрока для перевода:", reply_markup=kb)

@dp.callback_query_handler(lambda c: c.data and c.data.startswith("transfer:"))
async def process_transfer(callback_query: types.CallbackQuery):
    target_id = int(callback_query.data.split(":")[1])
    await bot.answer_callback_query(callback_query.id)
    await bot.send_message(callback_query.from_user.id, "💵 Введи сумму для перевода:")
    
    def check(m):
        return m.from_user.id == callback_query.from_user.id and m.text.isdigit()
    
    try:
        msg = await dp.bot.wait_for('message', timeout=30, check=check)
        amount = int(msg.text)
        cur.execute("SELECT balance FROM users WHERE user_id=?", (callback_query.from_user.id,))
        balance = cur.fetchone()[0]
        if balance < amount:
            return await msg.reply("❌ Недостаточно средств")
        cur.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (amount, callback_query.from_user.id))
        cur.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, target_id))
        db.commit()
        cur.execute("SELECT full_name FROM users WHERE user_id=?", (target_id,))
        target_name = cur.fetchone()[0]
        await msg.reply(f"✅ Перевод {amount}₽ выполнен {target_name}")
        await bot.send_message(target_id, f"💰 Тебе перевели {amount}₽ от {callback_query.from_user.full_name}")
    except asyncio.TimeoutError:
        await callback_query.message.reply("❌ Время ввода истекло")

# ---------- ШТРАФЫ ВИТАЛИКА ----------
async def vitalik_task():
    while True:
        await asyncio.sleep(random.randint(1800,3600))  # каждые 30-60 минут
        cur.execute("SELECT user_id, balance FROM users")
        users = cur.fetchall()
        for uid, bal in users:
            penalty = random.randint(50,200)
            new_balance = max(bal - penalty, 0)
            cur.execute("UPDATE users SET balance=? WHERE user_id=?", (new_balance, uid))
            db.commit()
            try:
                await bot.send_message(uid, f"👮 Виталик наложил штраф {penalty}₽")
            except:
                pass

# ---------- РАССЫЛКА ----------
@dp.message_handler(lambda m: m.text == "📢 Рассылка")
async def mailing(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return await message.answer("❌ Не для тебя")
    await message.answer("✍️ Напиши текст рассылки следующим сообщением:")
    dp.register_message_handler(send_mailing, state=None)

async def send_mailing(message: types.Message):
    text = message.text
    cur.execute("SELECT user_id FROM users")
    users = cur.fetchall()
    sent = 0
    for (uid,) in users:
        try:
            await bot.send_message(uid, text)
            sent += 1
        except:
            pass
    await message.answer(f"📨 Рассылка отправлена ({sent})")
    dp.message_handlers.unregister(send_mailing)

# ---------- ЗАПУСК ----------
if __name__ == "__main__":
    loop = asyncio.get_event_loop()
    loop.create_task(vitalik_task())
    print("BOT STARTED")
    executor.start_polling(dp, skip_updates=True)