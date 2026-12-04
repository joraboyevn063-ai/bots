"""Educational Telegram bot for stock prices and public news."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import sqlite3
from datetime import datetime, time
from zoneinfo import ZoneInfo

import feedparser
import requests
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

load_dotenv()
TZ = ZoneInfo("Asia/Tashkent")
DB_PATH = os.getenv("DATABASE_PATH", "subscribers.sqlite3")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TICKER_RE = re.compile(r"^[A-Za-z0-9.^=_-]{1,20}$")
HTTP = requests.Session()
HTTP.headers.update({"User-Agent": "StockStudyTelegramBot/1.0 (educational use)"})

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
)
log = logging.getLogger("stock-study-bot")


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as db:
        db.execute("CREATE TABLE IF NOT EXISTS subscribers (chat_id INTEGER PRIMARY KEY)")
        db.execute("CREATE TABLE IF NOT EXISTS chat_settings (chat_id INTEGER PRIMARY KEY, tickers TEXT NOT NULL)")


def get_subscribers() -> list[int]:
    with sqlite3.connect(DB_PATH) as db:
        return [row[0] for row in db.execute("SELECT chat_id FROM subscribers")]


def change_subscription(chat_id: int, subscribe: bool) -> None:
    with sqlite3.connect(DB_PATH) as db:
        if subscribe:
            db.execute("INSERT OR IGNORE INTO subscribers(chat_id) VALUES (?)", (chat_id,))
        else:
            db.execute("DELETE FROM subscribers WHERE chat_id = ?", (chat_id,))


def get_chat_tickers(chat_id: int) -> list[str]:
    with sqlite3.connect(DB_PATH) as db:
        row = db.execute("SELECT tickers FROM chat_settings WHERE chat_id = ?", (chat_id,)).fetchone()
    return row[0].split(",") if row else ["AAPL", "MSFT"]


def set_chat_tickers(chat_id: int, tickers: list[str]) -> None:
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            "INSERT INTO chat_settings(chat_id, tickers) VALUES (?, ?) "
            "ON CONFLICT(chat_id) DO UPDATE SET tickers = excluded.tickers",
            (chat_id, ",".join(tickers)),
        )


def parse_tickers(text: str) -> list[str]:
    found: list[str] = []
    for part in re.split(r"[\s,]+", text.strip()):
        ticker = part.upper().lstrip("$")
        if ticker and TICKER_RE.fullmatch(ticker) and ticker not in found:
            found.append(ticker)
    return found[:8]


def get_quote(ticker: str) -> str:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
    response = HTTP.get(url, params={"range": "5d", "interval": "1d"}, timeout=12)
    response.raise_for_status()
    result = response.json()["chart"]["result"]
    if not result:
        raise ValueError("Ticker topilmadi")
    item = result[0]
    closes = [x for x in item["indicators"]["quote"][0].get("close", []) if x is not None]
    if not closes:
        raise ValueError("Narx ma'lumoti mavjud emas")
    meta = item["meta"]
    latest = float(closes[-1])
    previous = float(closes[-2]) if len(closes) > 1 else float(meta.get("chartPreviousClose", latest))
    change = latest - previous
    percent = (change / previous * 100) if previous else 0
    currency = meta.get("currency", "")
    timestamps = item.get("timestamp", [])
    as_of = datetime.fromtimestamp(timestamps[-1], TZ).strftime("%Y-%m-%d") if timestamps else "sana noma’lum"
    return f"{ticker} ({as_of}): {latest:,.2f} {currency} | oldingi yopilishdan {change:+,.2f} ({percent:+.2f}%)"


def get_news(ticker: str, limit: int = 4, question: str = "") -> list[str]:
    query = requests.utils.quote(f"{ticker} stock {question}".strip())
    url = f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
    response = HTTP.get(url, timeout=12)
    response.raise_for_status()
    feed = feedparser.parse(response.content)
    items = []
    for entry in feed.entries[:limit]:
        title = re.sub(r"\s+", " ", entry.get("title", "")).strip()
        source = entry.get("source", {}).get("title", "Manba")
        date = entry.get("published", "sana ko‘rsatilmagan")
        link = entry.get("link", "")
        if title:
            items.append(f"• {title}\n  {source} · {date}\n  {link}")
    return items


def ticker_report(ticker: str, question: str = "") -> str:
    sections = [f"📊 {ticker} bo‘yicha ma’lumot", ""]
    try:
        sections.append(get_quote(ticker))
    except Exception as exc:  # network/provider errors should not stop the news section
        log.info("Quote lookup failed for %s: %s", ticker, exc)
        sections.append("Narx ma’lumotini hozir olib bo‘lmadi.")
    sections.extend(["", "📰 So‘nggi topilgan xabarlar:"])
    try:
        news = get_news(ticker, question=question)
        sections.extend(news or ["Hozircha mos xabar topilmadi."])
    except Exception as exc:
        log.info("News lookup failed for %s: %s", ticker, exc)
        sections.append("Yangiliklarni hozir olib bo‘lmadi.")
    sections.extend(["", "Ma’lumotlar kechikishi yoki xato bo‘lishi mumkin. Bu savdo tavsiyasi emas."])
    return "\n".join(sections)


HELP = (
    "Salom! Men aksiyalar haqida ma’lumot topish va trading asoslarini o‘rganishga yordam beraman.\n\n"
    "Buyruqlar:\n"
    "/news AAPL — narx va yangiliklar\n"
    "/ask TSLA savolingiz — ticker haqida ma’lumot va o‘quv izoh\n"
    "/learn — qisqa dars\n"
    "/subscribe — har kuni dayjest yoqish\n"
    "/unsubscribe — dayjestni o‘chirish\n\n"
    "Bir xabarda ko‘pi bilan 8 ta ticker yuborishingiz mumkin."
)

LESSONS = [
    "Dars 1/4: Ticker — aksiyaning birjadagi qisqa belgisi (masalan, AAPL). Narxni tekshirganda birja va valyutani ham ko‘r.",
    "Dars 2/4: Foiz o‘zgarishi ikki narx farqini taqqoslaydi. Bir kunlik o‘zgarish kompaniyaning uzoq muddatli qiymatini o‘zi bilan belgilamaydi.",
    "Dars 3/4: Yangilik sarlavhasi butun voqeani bermaydi. Sana, manba va maqola mazmunini tekshir; mish-mishlarni fakt deb qabul qilma.",
    "Dars 4/4: Riskni oldindan o‘yla. Demo kundalikda sabab, reja va natijani yoz; qarz yoki kredit yelkasi bilan mashq qilma.",
]


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(HELP)


async def news_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    tickers = parse_tickers(" ".join(context.args))
    if not tickers:
        await update.effective_message.reply_text("Ticker yozing, masalan: /news AAPL yoki /news AAPL MSFT")
        return
    for ticker in tickers:
        report = await asyncio.to_thread(ticker_report, ticker)
        await update.effective_message.reply_text(report, disable_web_page_preview=True)


async def ask_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) < 2:
        await update.effective_message.reply_text("Masalan: /ask MSFT kompaniya haqidagi bugungi xabarlar nima?")
        return
    ticker = parse_tickers(context.args[0])
    if not ticker:
        await update.effective_message.reply_text("Ticker formati tushunarsiz. Masalan: /ask AAPL savolim")
        return
    question = " ".join(context.args[1:])
    report = await asyncio.to_thread(ticker_report, ticker[0], question)
    await update.effective_message.reply_text(
        f"Savoling: {question}\n\n{report}\n\n"
        "Men umumiy ma’lumot va o‘quv izoh bera olaman. Yangiliklar narxga qanday ta’sir qilishini aniq aytib bo‘lmaydi.",
        disable_web_page_preview=True,
    )


async def learn_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    state = context.user_data
    lesson_no = state.get("lesson_no", 0)
    await update.effective_message.reply_text(LESSONS[lesson_no % len(LESSONS)])
    state["lesson_no"] = lesson_no + 1


async def subscribe_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    change_subscription(update.effective_chat.id, True)
    await update.effective_message.reply_text(
        "Dayjest yoqildi. Har kuni 09:00 da xabar olasiz. Tickerlarni /tickers AAPL MSFT bilan sozlang."
    )


async def unsubscribe_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    change_subscription(update.effective_chat.id, False)
    await update.effective_message.reply_text("Kunlik dayjest o‘chirildi.")


async def tickers_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    if not context.args:
        tickers = get_chat_tickers(chat_id)
        await update.effective_message.reply_text("Joriy tickerlar: " + ", ".join(tickers) + "\nO‘zgartirish: /tickers AAPL MSFT")
        return
    tickers = parse_tickers(" ".join(context.args))
    if not tickers:
        await update.effective_message.reply_text("Kamida bitta ticker kiriting, masalan: /tickers AAPL MSFT")
        return
    set_chat_tickers(chat_id, tickers)
    await update.effective_message.reply_text("Tickerlar saqlandi: " + ", ".join(tickers))


async def daily_digest(context: ContextTypes.DEFAULT_TYPE) -> None:
    for chat_id in get_subscribers():
        try:
            for ticker in get_chat_tickers(chat_id):
                report = await asyncio.to_thread(ticker_report, ticker)
                await context.bot.send_message(chat_id=chat_id, text=report, disable_web_page_preview=True)
        except Exception as exc:
            log.info("Digest could not be sent to chat %s: %s", chat_id, exc)


def main() -> None:
    if not BOT_TOKEN or BOT_TOKEN == "put_your_bot_token_here":
        raise SystemExit("TELEGRAM_BOT_TOKEN topilmadi. .env.example faylidan .env yarating va tokenni o‘sha yerga kiriting.")
    init_db()
    hour_text, minute_text = os.getenv("DAILY_DIGEST_TIME", "09:00").split(":", 1)
    hour, minute = int(hour_text), int(minute_text)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise SystemExit("DAILY_DIGEST_TIME HH:MM formatida bo‘lishi kerak.")
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", start))
    app.add_handler(CommandHandler("news", news_command))
    app.add_handler(CommandHandler("ask", ask_command))
    app.add_handler(CommandHandler("learn", learn_command))
    app.add_handler(CommandHandler("subscribe", subscribe_command))
    app.add_handler(CommandHandler("unsubscribe", unsubscribe_command))
    app.add_handler(CommandHandler("tickers", tickers_command))
    app.job_queue.run_daily(daily_digest, time=time(hour=hour, minute=minute, tzinfo=TZ), name="daily-digest")
    log.info("Bot started; daily digest is scheduled for %02d:%02d Asia/Tashkent", hour, minute)
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
