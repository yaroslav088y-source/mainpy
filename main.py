import asyncio
import random
import sqlite3
from datetime import datetime, timedelta

from telegram import (
    Update,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove
)
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

# ================== НАСТРОЙКИ ==================

BOT_TOKEN = "8451168327:AAGQffadqqBg3pZNQnjctVxH-dUgXsovTr4"
ADMIN_ID = 5775839902  # твой TG id
DB_NAME = "bot.db"

# ================== БАЗА ==================

db = sqlite3.connect(DB_NAME, check_same_thread=False)
sql = db.cursor()

sql.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT,
    balance INTEGER DEFAULT 0,
    last_salary TEXT
)
""")
db.commit()

# ================== СОСТОЯНИЯ ==================

transfer_state = {}
salary_state = {}

# ================== КНОПКИ ==================

def main_kb():
    return ReplyKeyboardMarkup(
        [
            ["💰 Баланс", "💸 Перевод"],
            ["🛠 Работа", "🏪 Магазин"],
        ],
        resize_keyboard=True
    )

# ================== УТИЛИТЫ ==================

def ensure_user(uid, name):
    sql.execute("SELECT id FROM users WHERE id = ?", (uid,))
    if not sql.fetchone():
        sql.execute(
            "INSERT INTO users (id, name, balance, last_salary) VALUES (?, ?, 0, ?)",
            (uid, name, "")
        )
        db.commit()

def get_balance(uid):
    sql.execute("SELECT balance FROM users WHERE id = ?", (uid,))
    return sql.fetchone()[0]

def change_balance(uid, amount):
    sql.execute("UPDATE users SET balance = balance + ? WHERE id = ?", (amount, uid))
    db.commit()

# ================== /start ==================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.chat.type != "private":
        return

    user = update.effective_user
    ensure_user(user.id, user.first_name)

    await update.message.reply_text(
        f"👋 Добро пожаловать, {user.first_name}\n\n"
        "Это рабочий бот. Деньги, штрафы и жизнь.\n"
        "Береги баланс.",
        reply_markup=main_kb()
    )

# ================== БАЛАНС ==================

async def balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    bal = get_balance(uid)
    await update.message.reply_text(f"💰 Баланс: {bal}₽")

# ================== РАБОТА ==================

async def work(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    if uid in salary_state:
        await update.message.reply_text("⏳ Ты уже на смене")
        return

    minutes = random.randint(5, 10)
    end_time = datetime.now() + timedelta(minutes=minutes)

    salary_state[uid] = end_time

    await update.message.reply_text(
        f"🛠 Смена началась\n⏱ Длительность: {minutes} мин"
    )

    async def finish():
        await asyncio.sleep(minutes * 60)
        reward = random.randint(200, 800)
        change_balance(uid, reward)
        salary_state.pop(uid, None)
        await context.bot.send_message(
            uid,
            f"✅ Смена окончена\n💵 Получка: {reward}₽",
            reply_markup=main_kb()
        )

    asyncio.create_task(finish())

# ================== ПЕРЕВОД ==================

async def transfer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    sql.execute("SELECT id, name FROM users WHERE id != ?", (uid,))
    users = sql.fetchall()

    if not users:
        await update.message.reply_text("❌ Некому переводить")
        return

    keyboard = [[name] for _, name in users]

    transfer_state[uid] = {"step": "choose"}

    await update.message.reply_text(
        "💸 Выбери игрока:",
        reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
    )

# ================== МАГАЗИН ==================

async def shop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🏪 Магазин\n\n"
        "— Пока пусто\n"
        "— Виталика не купишь",
        reply_markup=main_kb()
    )

# ================== РАССЫЛКА ==================

async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return

    text = " ".join(context.args)
    if not text:
        await update.message.reply_text("❌ Текст?")
        return

    sql.execute("SELECT id FROM users")
    users = sql.fetchall()

    for (uid,) in users:
        try:
            await context.bot.send_message(uid, f"📢 {text}")
        except:
            pass

    await update.message.reply_text("✅ Рассылка завершена")

# ================== ШТРАФЫ ВИТАЛИКА ==================

async def vitalik_fines(app):
    while True:
        await asyncio.sleep(random.randint(1800, 3600))

        sql.execute("SELECT id FROM users")
        users = sql.fetchall()

        if not users:
            continue

        victim = random.choice(users)[0]
        fine = random.randint(50, 300)

        if get_balance(victim) >= fine:
            change_balance(victim, -fine)
            await app.bot.send_message(
                victim,
                f"😈 Виталик оштрафовал тебя на {fine}₽"
            )

# ================== ТЕКСТ ==================

async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    text = update.message.text

    # --- перевод ---
    if uid in transfer_state:
        state = transfer_state[uid]

        if state["step"] == "choose":
            sql.execute("SELECT id FROM users WHERE name = ?", (text,))
            row = sql.fetchone()
            if not row:
                await update.message.reply_text("❌ Игрок не найден")
                return

            state["to"] = row[0]
            state["step"] = "amount"
            await update.message.reply_text("💰 Введи сумму:")
            return

        if state["step"] == "amount":
            if not text.isdigit():
                await update.message.reply_text("❌ Введи число")
                return

            amount = int(text)
            if amount <= 0 or get_balance(uid) < amount:
                await update.message.reply_text("❌ Неверная сумма")
                transfer_state.pop(uid, None)
                return

            change_balance(uid, -amount)
            change_balance(state["to"], amount)

            await update.message.reply_text(
                f"✅ Перевод {amount}₽ выполнен",
                reply_markup=main_kb()
            )
            transfer_state.pop(uid, None)
            return

    # --- кнопки ---
    if text == "💰 Баланс":
        await balance(update, context)
    elif text == "🛠 Работа":
        await work(update, context)
    elif text == "💸 Перевод":
        await transfer(update, context)
    elif text == "🏪 Магазин":
        await shop(update, context)

# ================== MAIN ==================

async def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("broadcast", broadcast))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    asyncio.create_task(vitalik_fines(app))

    print("BOT STARTED")
    await app.run_polling()

if __name__ == "__main__":
    asyncio.run(main())