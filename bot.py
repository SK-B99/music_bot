"""
Telegram Music Bot — Prospergyinka's Music Distribution Bot
-------------------------------------------------------------
Lets users search a catalog by artist/song/album, download tracks
or full albums (as zip), with a free-tier limit (20 downloads)
before requiring payment to continue.

Requirements:
    pip install python-telegram-bot==21.* python-dotenv

Setup:
    1. Create a bot via @BotFather on Telegram, get the token.
    2. Put your music files in ./library/<Artist>/<Album>/<track>.mp3
    3. Fill out catalog.json (see build_catalog_example.py) or run
       the scan_library() helper below to auto-generate it.
    4. Set BOT_TOKEN in a .env file.
    5. Run: python bot.py
"""

import json
import logging
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
LIBRARY_DIR = Path("library")
CATALOG_FILE = Path("catalog.json")
DB_FILE = "musicbot.db"
FREE_DOWNLOAD_LIMIT = 20
PAYMENT_LINK = os.getenv("PAYMENT_LINK", "https://your-payment-link.example.com")

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------
# Database
# ---------------------------------------------------------------

def init_db():
    conn = sqlite3.connect(DB_FILE)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            telegram_id INTEGER PRIMARY KEY,
            username TEXT,
            download_count INTEGER DEFAULT 0,
            is_paid INTEGER DEFAULT 0,
            paid_until TEXT,
            created_at TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def get_or_create_user(telegram_id: int, username: str):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,))
    row = cur.fetchone()
    if row is None:
        cur.execute(
            "INSERT INTO users (telegram_id, username, download_count, is_paid, created_at) "
            "VALUES (?, ?, 0, 0, ?)",
            (telegram_id, username, datetime.utcnow().isoformat()),
        )
        conn.commit()
        cur.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,))
        row = cur.fetchone()
    conn.close()
    return row  # (telegram_id, username, download_count, is_paid, paid_until, created_at)


def increment_download(telegram_id: int):
    conn = sqlite3.connect(DB_FILE)
    conn.execute(
        "UPDATE users SET download_count = download_count + 1 WHERE telegram_id = ?",
        (telegram_id,),
    )
    conn.commit()
    conn.close()


def set_paid(telegram_id: int, paid_until: str):
    conn = sqlite3.connect(DB_FILE)
    conn.execute(
        "UPDATE users SET is_paid = 1, paid_until = ? WHERE telegram_id = ?",
        (paid_until, telegram_id),
    )
    conn.commit()
    conn.close()


def user_can_download(user_row) -> bool:
    _, _, download_count, is_paid, paid_until, _ = user_row
    if is_paid:
        if paid_until is None:
            return True
        if datetime.fromisoformat(paid_until) > datetime.utcnow():
            return True
    return download_count < FREE_DOWNLOAD_LIMIT


# ---------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------

def load_catalog() -> list[dict]:
    """
    catalog.json shape:
    [
      {
        "artist": "Prospergyinka",
        "album": "Album Title",
        "track": "Track Title",
        "file_path": "library/Prospergyinka/Album Title/01 Track.mp3"
      },
      ...
    ]
    """
    if not CATALOG_FILE.exists():
        return []
    with open(CATALOG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def search_catalog(query: str, catalog: list[dict]) -> list[dict]:
    query = query.lower().strip()
    results = [
        item
        for item in catalog
        if query in item["artist"].lower()
        or query in item["album"].lower()
        or query in item["track"].lower()
    ]
    return results[:15]  # cap results shown


def group_by_album(results: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for item in results:
        key = f"{item['artist']} — {item['album']}"
        grouped.setdefault(key, []).append(item)
    return grouped


# ---------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    get_or_create_user(update.effective_user.id, update.effective_user.username or "")
    await update.message.reply_text(
        "Hi! Send me an artist, song, or album name and I'll find it for you.\n\n"
        f"You get {FREE_DOWNLOAD_LIMIT} free downloads. After that, you can unlock more."
    )


async def handle_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.message.text
    catalog = load_catalog()
    results = search_catalog(query, catalog)

    if not results:
        await update.message.reply_text("No matches found. Try another name.")
        return

    grouped = group_by_album(results)
    buttons = []
    for i, (album_key, tracks) in enumerate(grouped.items()):
        buttons.append(
            [InlineKeyboardButton(f"📀 {album_key} ({len(tracks)} tracks)", callback_data=f"album:{i}")]
        )
        for j, track in enumerate(tracks):
            buttons.append(
                [InlineKeyboardButton(f"  🎵 {track['track']}", callback_data=f"track:{i}:{j}")]
            )

    # Stash the grouped results in user_data so callback can retrieve them
    context.user_data["last_results"] = list(grouped.items())

    await update.message.reply_text(
        "Here's what I found:", reply_markup=InlineKeyboardMarkup(buttons)
    )


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user = update.effective_user
    user_row = get_or_create_user(user.id, user.username or "")

    if not user_can_download(user_row):
        await query.message.reply_text(
            "You've hit your free download limit (20).\n"
            f"Unlock more here: {PAYMENT_LINK}"
        )
        return

    data = query.data
    grouped = context.user_data.get("last_results", [])

    if data.startswith("track:"):
        _, i, j = data.split(":")
        _, tracks = grouped[int(i)]
        track = tracks[int(j)]
        await send_file(query, track["file_path"], track["track"])
        increment_download(user.id)

    elif data.startswith("album:"):
        _, i = data.split(":")
        album_key, tracks = grouped[int(i)]
        zip_path = build_album_zip(album_key, tracks)
        await send_file(query, zip_path, f"{album_key}.zip")
        increment_download(user.id)


async def send_file(query, file_path: str, display_name: str):
    path = Path(file_path)
    if not path.exists():
        await query.message.reply_text(f"Sorry, couldn't find the file for {display_name}.")
        return
    with open(path, "rb") as f:
        await query.message.reply_document(document=f, filename=path.name)


def build_album_zip(album_key: str, tracks: list[dict]) -> str:
    """Zips all track files for an album into a temp file and returns its path."""
    safe_name = "".join(c for c in album_key if c.isalnum() or c in " -_").strip()
    tmp_dir = Path("tmp_zips")
    tmp_dir.mkdir(exist_ok=True)
    zip_base = tmp_dir / safe_name
    src_dir = tmp_dir / f"{safe_name}_src"
    src_dir.mkdir(exist_ok=True)

    for track in tracks:
        src = Path(track["file_path"])
        if src.exists():
            shutil.copy(src, src_dir / src.name)

    zip_path = shutil.make_archive(str(zip_base), "zip", src_dir)
    shutil.rmtree(src_dir)
    return zip_path


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_row = get_or_create_user(update.effective_user.id, update.effective_user.username or "")
    _, _, download_count, is_paid, paid_until, _ = user_row
    remaining = max(0, FREE_DOWNLOAD_LIMIT - download_count)
    msg = f"Downloads used: {download_count}\n"
    msg += f"Paid: {'Yes' if is_paid else 'No'}\n"
    if not is_paid:
        msg += f"Free downloads remaining: {remaining}"
    await update.message.reply_text(msg)


# ---------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------

def main():
    if not BOT_TOKEN:
        raise RuntimeError("Set BOT_TOKEN in your .env file")

    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_search))
    app.add_handler(CallbackQueryHandler(handle_callback))

    logger.info("Bot starting...")
    app.run_polling()


if __name__ == "__main__":
    main()