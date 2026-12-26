# -*- coding: utf-8 -*-
"""Слои Telegram-бота: команды, клавиатуры, автопубликации."""
import asyncio
import logging
import os
import random
import time
from datetime import date, datetime

from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction, ParseMode
from telegram.error import Forbidden, TelegramError
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)

from . import content as C
from . import media as M
from . import storage as S
from .config import OWNER_IDS, PUBLISH_HOURS, TOKEN

log = logging.getLogger("motivo")

MAIN_MENU = InlineKeyboardMarkup([
    [InlineKeyboardButton("🔥 Зарядись сейчас", callback_data="boost"),
     InlineKeyboardButton("🖼 Цитата-постер", callback_data="poster")],
    [InlineKeyboardButton("🎬 Мотивационное видео", callback_data="video"),
     InlineKeyboardButton("🏆 Челлендж дня", callback_data="challenge")],
    [InlineKeyboardButton("🧠 Совет по росту", callback_data="advice"),
     InlineKeyboardButton("✨ Аффирмация", callback_data="affirmation")],
    [InlineKeyboardButton("✅ Я сделал сегодня главное", callback_data="checkin"),
     InlineKeyboardButton("📊 Мой прогресс", callback_data="stats")],
])

WELCOME = (
    "🚀 <b>Добро пожаловать в MOTIVO</b> — твой личный генератор мотивации.\n\n"
    "Здесь каждый день рождаются уникальные тексты, постеры и видео: ни одного "
    "повтора, только топливо для роста.\n\n"
    "⏰ Авто-зарядка трижды в день: утро (энергия), день (фокус), вечер (сверка с собой).\n"
    "Нажми кнопку ниже или напиши /menu в любой момент."
)

HELP = (
    "📖 <b>Команды MOTIVO</b>\n\n"
    "/start — приветствие и меню\n"
    "/menu — главное меню\n"
    "/quote — случайная цитата (текст)\n"
    "/poster — красивый постер с цитатой 🖼\n"
    "/video — сгенерированное мотивационное видео 🎬\n"
    "/boost — мощный призыв-пинок прямо сейчас 🔥\n"
    "/advice — совет по саморазвитию 🧠\n"
    "/challenge — челлендж дня 🏆\n"
    "/affirmation — аффирмация ✨\n"
    "/checkin — отметить выполнение дня (серия 🔥)\n"
    "/stats — подписка и статистика\n"
    "/unsubscribe — отключить авто-рассылку\n"
    "/subscribe — включить обратно"
)


def _seed_for_slot(slot: int) -> int:
    d = date.today()
    return int(f"{d.year}{d.month:02d}{d.day:02d}{slot}")


async def safe_send(bot: Bot, chat_id: int, **kwargs):
    """Отправка с защитой от заблокированных ботом чатов. True если доставлено."""
    try:
        if kwargs.get("photo"):
            await bot.send_chat_action(chat_id, ChatAction.UPLOAD_PHOTO)
        elif kwargs.get("video"):
            await bot.send_chat_action(chat_id, ChatAction.UPLOAD_VIDEO)
        await bot.send_message(chat_id, disable_web_page_preview=True, **kwargs)
        return True
    except Forbidden:
        S.unsubscribe(chat_id)
    except TelegramError as e:
        log.warning("send fail %s: %s", chat_id, e)
    return False


# ------------------------------------------------------------ хендлеры ------
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    S.add_user(u.id, u.username or "", u.first_name or "")
    await update.message.reply_html(WELCOME, reply_markup=MAIN_MENU)


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Выбирай, чем зарядиться прямо сейчас 👇",
                                    reply_markup=MAIN_MENU)


async def cmd_quote(update: Update, context: ContextTypes.DEFAULT_TYPE):
    item = C.gen_quote()
    await update.message.reply_text(item.text)


async def send_poster(bot: Bot, chat_id: int, rng=None):
    rng = rng or random
    item = C.gen_quote(rng)
    seed = rng.randrange(10 ** 9)
    path = await asyncio.to_thread(M.make_quote_image, item.caption, item.author, seed)
    sent = await safe_send(bot, chat_id, photo=open(path, "rb"),
                           caption=f"«{item.caption}»\n— {item.author}\n\nMOTIVO · ежедневный постер")
    try:
        os.remove(path)
    except OSError:
        pass
    return sent


async def cmd_poster(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_chat_action(ChatAction.TYPING)
    await send_poster(context.bot, update.effective_chat.id)


async def send_video(bot: Bot, chat_id: int, rng=None):
    """Генерирует анимированное видео; при отсутствии ffmpeg шлёт GIF из кадров."""
    rng = rng or random
    item = rng.choice([C.gen_quote(rng), C.gen_cta(rng)])
    text = item.caption
    author = item.author if item.kind == "quote" else "MOTIVO"
    seed = rng.randrange(10 ** 9)
    path = await asyncio.to_thread(M.make_motivation_video, text, author, seed, 6.0, 24)
    if path:
        with open(path, "rb") as f:
            try:
                await bot.send_video(chat_id, f, caption=f"{text}\n— {author}", supports_streaming=True)
            finally:
                try:
                    os.remove(path)
                except OSError:
                    pass
        return True
    # fallback: анимированный GIF
    gif = await asyncio.to_thread(_make_gif_fallback, text, author, seed)
    if gif:
        with open(gif, "rb") as f:
            await bot.send_animation(chat_id, f, caption=f"{text}\n— {author}")
        try:
            os.remove(gif)
        except OSError:
            pass
        return True
    await safe_send(bot, chat_id, text=f"🎬 {text}\n— {author}")
    return True


def _make_gif_fallback(text, author, seed):
    frames = []
    for i in range(0, 36, 2):
        fr = M._video_frame(seed % len(M.PALETTES), i / 34, text, author, w=480, h=854)
        frames.append(fr.convert("P", palette=fr.ADAPTIVE))
    out = os.path.join(M.OUTPUT_DIR, f"anim_{seed}.gif")
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=90, loop=0)
    return out


async def cmd_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🎬 Рендерю тебе персональное мотивационное видео… 5–15 секунд.")
    await send_video(context.bot, update.effective_chat.id)


async def cmd_boost(update: Update, context: ContextTypes.DEFAULT_TYPE):
    item = C.gen_cta()
    await update.message.reply_text(item.text)


async def cmd_advice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    item = C.gen_advice()
    await update.message.reply_text(item.text)


async def cmd_challenge(update: Update, context: ContextTypes.DEFAULT_TYPE):
    item = C.gen_challenge()
    await update.message.reply_text(item.text)


async def cmd_affirmation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    item = C.gen_affirmation()
    await update.message.reply_text(item.text)


async def cmd_checkin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    S.add_user(u.id, u.username or "", u.first_name or "")
    streak = S.check_in(u.id, date.today().isoformat())
    fire = "🔥" * min(streak, 10)
    msg = (f"✅ Зафиксировано! Ты победил сегодняшний день.\n\n"
           f"Серия: {streak} дн. {fire}\n\n"
           f"{'Ты из тех, кто не останавливается. Держи ритм!' if streak >= 3 else 'Завтра — ещё один кирпич в твою империю.'}")
    await update.message.reply_text(msg)


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    total = S.user_count()
    posts = S.posts_today()
    streak = 0
    r = S._conn().execute("SELECT streak FROM users WHERE id=?", (uid,)).fetchone()
    if r:
        streak = r["streak"] or 0
    await update.message.reply_text(
        f"📊 <b>Статистика MOTIVO</b>\n\n"
        f"Подписчиков заряженных: {total}\n"
        f"Публикаций сегодня: {posts}\n"
        f"Твоя серия дней: {streak} 🔥\n"
        f"Авто-выходы: {', '.join(f'{h}:00' for h in PUBLISH_HOURS)}",
        parse_mode=ParseMode.HTML)


async def cmd_unsub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    S.unsubscribe(update.effective_user.id)
    await update.message.reply_text("🔕 Авто-рассылка выключена. Меню и кнопки работают. Вернуть: /subscribe")


async def cmd_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    S.add_user(u.id, u.username or "", u.first_name or "")
    await update.message.reply_text("🔔 Готово! Три заряда в день снова у тебя.")


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data
    chat_id = q.message.chat_id
    if data == "menu":
        await q.edit_message_text("Выбирай, чем зарядиться 👇", reply_markup=MAIN_MENU)
    elif data == "boost":
        await safe_send(context.bot, chat_id, text=C.gen_cta().text)
    elif data == "poster":
        await q.message.reply_text("🖼 Создаю постер…")
        await send_poster(context.bot, chat_id)
    elif data == "video":
        await q.message.reply_text("🎬 Рендерю видео… это займёт несколько секунд.")
        await send_video(context.bot, chat_id)
    elif data == "challenge":
        await safe_send(context.bot, chat_id, text=C.gen_challenge().text)
    elif data == "advice":
        await safe_send(context.bot, chat_id, text=C.gen_advice().text)
    elif data == "affirmation":
        await safe_send(context.bot, chat_id, text=C.gen_affirmation().text)
    elif data == "checkin":
        await cmd_checkin(update, context)
    elif data == "stats":
        await cmd_stats(update, context)


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip().lower()
    if text in ("готов", "приму вызов", "начинаю"):
        await update.message.reply_text(
            "🤝 Принято! Напиши /checkin вечером, когда выполнишь. Серия начата. Поехали! 💪")
    elif text in ("привет", "hi", "hello", "заряди", "мотивируй"):
        await update.message.reply_text(C.gen_cta().text)
    else:
        await update.message.reply_text("Жми /menu — там вся сила 👇", reply_markup=MAIN_MENU)


# ------------------------------------------------------ автопубликации -----
SLOT_THEMES = {0: "morning", 1: "day", 2: "evening"}


def build_broadcast_items(slot: int):
    """Формирует контент для слота: текст + опционально постер/видео."""
    rng = random.Random(_seed_for_slot(slot))
    theme = SLOT_THEMES.get(slot, "day")
    items = []
    greet = C.greeting({"morning": 7, "day": 13, "evening": 20}[theme], rng)

    if theme == "morning":
        ch = C.gen_challenge(rng)
        items.append(("text", f"☀️ ДОБРОЕ УТРО, ВОИН.\n\n{greet}\n\n{ch.text}"))
        items.append(("poster", ch))
    elif theme == "day":
        boost = C.gen_cta(rng)
        items.append(("text", f"⚡ ПРОБУЖДЕНИЕ ДНЯ\n\n{greet}\n\n{boost.text}"))
        items.append(("poster", C.gen_quote(rng)))
    else:
        fact = C.gen_fact(rng)
        aff = C.gen_affirmation(rng)
        items.append(("text", f"🌙 ВЕЧЕРНЯЯ СВЕРКА\n\n{greet}\n\n{fact.text}\n\n{aff.text}"))
        items.append(("poster", C.gen_quote(rng)))
    return theme, items


async def broadcast(app: Application, slot: int):
    theme, items = build_broadcast_items(slot)
    subs = S.subscribers()
    log.info("Broadcast slot=%s theme=%s to %s users", slot, theme, len(subs))
    for uid in subs:
        for kind, payload in items:
            try:
                if kind == "text":
                    await safe_send(app.bot, uid, text=payload)
                elif kind == "poster":
                    await send_poster(app.bot, uid, rng=random.Random(_seed_for_slot(slot) * 31 + uid))
                elif kind == "video":
                    await send_video(app.bot, uid, rng=random.Random(_seed_for_slot(slot) * 17 + uid))
                await asyncio.sleep(0.06)   # мягкий троттлинг под лимиты Telegram
            except Exception as e:
                log.warning("broadcast err %s: %s", uid, e)
    S.log_post(theme, len(subs), _seed_for_slot(slot))


async def job_morning(app: Application):
    await broadcast(app, 0)


async def job_day(app: Application):
    await broadcast(app, 1)


async def job_evening(app: Application):
    await broadcast(app, 2)


JOBS = [job_morning, job_day, job_evening]


async def post_init(app: Application):
    """Регистрирует три ежедневных авто-публикации (утро / день / вечер)."""
    for hour, job in zip(PUBLISH_HOURS, JOBS):
        app.job_queue.run_daily(job, time=datetime.now().replace(hour=hour, minute=0, second=0))
        log.info("Auto-publish scheduled at %02d:00", hour)
    me = await app.bot.get_me()
    cmds = [
        ("start", "Начать · главное меню"), ("menu", "Меню генератора"),
        ("boost", "🔥 Мощный призыв"), ("poster", "🖼 Постер с цитатой"),
        ("video", "🎬 Видео-мотивация"), ("quote", "Цитата"),
        ("advice", "🧠 Совет"), ("challenge", "🏆 Челлендж дня"),
        ("affirmation", "✨ Аффирмация"), ("checkin", "✅ Отметить день"),
        ("stats", "📊 Статистика"), ("help", "Справка"),
        ("subscribe", "🔔 Включить рассылку"), ("unsubscribe", "🔕 Выключить рассылку"),
    ]
    try:
        from telegram import BotCommand, BotCommandScopeDefault
        await app.bot.set_my_commands([BotCommand(c, d) for c, d in cmds],
                                      scope=BotCommandScopeDefault())
    except TelegramError as e:
        log.warning("set_my_commands failed: %s", e)
    log.info("Bot @%s online, subscribers: %s", me.username, S.user_count())


def build_app() -> Application:
    if not TOKEN:
        raise SystemExit("Не задан BOT_TOKEN. Экспортируйте переменную окружения BOT_TOKEN.")
    S.init_db()
    app = Application.builder().token(TOKEN).post_init(post_init).build()
    for h in [CommandHandler("start", cmd_start), CommandHandler("help", cmd_menu),
              CommandHandler("menu", cmd_menu), CommandHandler("quote", cmd_quote),
              CommandHandler("poster", cmd_poster), CommandHandler("video", cmd_video),
              CommandHandler("boost", cmd_boost), CommandHandler("advice", cmd_advice),
              CommandHandler("challenge", cmd_challenge),
              CommandHandler("affirmation", cmd_affirmation),
              CommandHandler("checkin", cmd_checkin), CommandHandler("stats", cmd_stats),
              CommandHandler("unsubscribe", cmd_unsub), CommandHandler("subscribe", cmd_sub),
              CallbackQueryHandler(on_callback),
              MessageHandler(filters.TEXT & ~filters.COMMAND, on_text)]:
        app.add_handler(h)
    return app
