import logging
from collections import defaultdict
from telegram import (
    Update,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    InputFile,
)
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from config import TOKEN, ADMIN_ID, BOT_LINK
from quiz_data import QUESTIONS, ANIMALS

# ---------------- ЛОГИРОВАНИЕ ----------------

logging.basicConfig(
    filename="logs/bot.log",
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# ---------------- АНТИ-СПАМ ----------------

USER_COOLDOWN = {}

async def check_flood(update: Update) -> bool:
    user_id = update.effective_user.id
    from time import time

    now = time()
    last = USER_COOLDOWN.get(user_id, 0)

    if now - last < 1:  # 1 секунда между запросами
        return True

    USER_COOLDOWN[user_id] = now
    return False


# ---------------- ВИКТОРИНА ----------------

def build_keyboard(question_index: int):
    question = QUESTIONS[question_index]
    buttons = [
        [InlineKeyboardButton(text, callback_data=f"answer:{question_index}:{key}")]
        for text, key in question["options"]
    ]
    return InlineKeyboardMarkup(buttons)


async def send_question(update: Update, context: ContextTypes.DEFAULT_TYPE, index: int):
    if index >= len(QUESTIONS):
        await finish_quiz(update, context)
        return

    q = QUESTIONS[index]
    text = f"Вопрос {index + 1}/{len(QUESTIONS)}:\n\n{q['text']}"

    keyboard = build_keyboard(index)

    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=keyboard)
    else:
        await update.message.reply_text(text, reply_markup=keyboard)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await check_flood(update):
        return

    context.user_data["scores"] = defaultdict(int)
    context.user_data["current_question"] = 0

    await update.message.reply_text(
        "Привет! 🐾\n\n"
        "Это бот Московского зоопарка. Давай узнаем, какое у тебя тотемное животное!"
    )

    await send_question(update, context, 0)


async def handle_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await check_flood(update):
        return

    query = update.callback_query
    await query.answer()

    _, q_index, animal_key = query.data.split(":")
    q_index = int(q_index)

    context.user_data["scores"][animal_key] += 1
    next_index = q_index + 1
    context.user_data["current_question"] = next_index

    await send_question(update, context, next_index)


# ---------------- РЕЗУЛЬТАТ ----------------

async def finish_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    scores = context.user_data.get("scores", {})
    best = max(scores, key=lambda k: scores[k])
    animal = ANIMALS[best]

    # Отправка изображения
    try:
        with open(animal["image"], "rb") as img:
            await update.effective_message.reply_photo(
                photo=InputFile(img),
                caption=f"🎉 {animal['title']}\n\n{animal['description']}",
            )
    except Exception as e:
        logger.error(f"Image error: {e}")
        await update.effective_message.reply_text(
            f"🎉 {animal['title']}\n\n{animal['description']}"
        )

    # Кнопки
    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("Узнать о программе опеки", callback_data="care")],
            [InlineKeyboardButton("Поделиться результатом", callback_data="share")],
            [InlineKeyboardButton("Связаться с сотрудником", callback_data="contact")],
            [InlineKeyboardButton("Попробовать ещё раз", callback_data="restart")],
        ]
    )

    await update.effective_message.reply_text("Что дальше?", reply_markup=keyboard)

    # Пересылка админу
    await context.bot.send_message(
        ADMIN_ID,
        f"Пользователь @{update.effective_user.username} получил результат: {animal['name']}",
    )


# ---------------- КНОПКИ ПОСЛЕ РЕЗУЛЬТАТА ----------------

async def handle_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "care":
        await query.edit_message_text(
            "Программа опеки — это возможность помочь конкретному животному.\n\n"
            "Средства идут на корм, ветеринарный уход и обогащение среды.\n"
            "Хочешь стать опекуном? Напиши сотруднику!"
        )

    elif query.data == "share":
        await query.edit_message_text(
            f"Поделись результатом с друзьями!\n\n"
            f"👉 {BOT_LINK}\n\n"
            "Скопируй и отправь:"
            "\n«Я прошёл викторину Московского зоопарка и узнал своё тотемное животное!»"
        )

    elif query.data == "contact":
        await query.edit_message_text(
            "Связаться с сотрудником:\n\n"
            "📧 example@moscowzoo.ru\n"
            "📞 +7 (999) 000‑00‑00\n\n"
            "Напиши, какое животное тебе выпало!"
        )

    elif query.data == "restart":
        context.user_data["scores"] = defaultdict(int)
        context.user_data["current_question"] = 0
        await query.edit_message_text("Начинаем заново! 🐾")
        await send_question(update, context, 0)


# ---------------- ОШИБКИ ----------------

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.error(msg="Exception", exc_info=context.error)


# ---------------- MAIN ----------------

def main():
    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(handle_answer, pattern=r"^answer:"))
    app.add_handler(CallbackQueryHandler(handle_info, pattern=r"^(care|share|contact|restart)$"))

    app.add_error_handler(error_handler)

    app.run_polling()


if __name__ == "__main__":
    main()