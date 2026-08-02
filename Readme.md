# Music Bot — Code Raccoon

A Telegram bot for distributing your own music. Users search by artist,
song, or album, then download individual tracks or full albums (as a
zip). Free tier: 20 downloads per user, then a payment link unlocks more.

## Setup

1. **Create the bot**
   - Message [@BotFather](https://t.me/BotFather) on Telegram
   - `/newbot`, follow the prompts, copy the token

2. **Install dependencies**
   ```
   pip install -r requirements.txt
   ```

3. **Add your music**
   Structure your files like this:
   ```
   library/
     Prospergyinka/
       Album Title/
         01 Track One.mp3
         02 Track Two.mp3
   ```

4. **Build the catalog**
   ```
   python build_catalog.py
   ```
   This scans `library/` and writes `catalog.json`.

5. **Configure environment**
   Copy `.env.example` to `.env` and fill in:
   - `BOT_TOKEN` — from BotFather
   - `PAYMENT_LINK` — a Gumroad/Payhip/Ko-fi link (or your own checkout page)

6. **Run**
   ```
   python bot.py
   ```

## How it works

- `/start` — greets the user, registers them in the database
- Typing any text — searches the catalog by artist/album/track name
- Tapping a track — sends that file, counts against the free limit
- Tapping an album — zips all its tracks and sends the zip
- `/status` — shows download count and remaining free downloads
- After 20 downloads, the bot replies with the payment link instead of
  sending files

## Notes on payment integration

This scaffold links out to an external payment page (Gumroad, Payhip,
Ko-fi, Stripe Payment Links, etc.) rather than handling payment
in-bot. That's the fastest way to ship. To confirm payment and unlock
a user automatically, you have two options:

1. **Webhook**: have your payment provider hit a small Flask/FastAPI
   endpoint on payment success, which calls `set_paid(telegram_id, ...)`
   in `bot.py`. You'd need the user's Telegram ID embedded in the
   checkout link (most providers support a custom "redirect URL" or
   metadata field for this).
2. **Telegram Payments API / Telegram Stars**: handles payment
   in-chat without leaving Telegram. More setup work but a smoother
   user experience. See:
   https://core.telegram.org/bots/payments

## Limits to know

- Telegram bots can send files up to 50MB via the Bot API directly
  (2GB if using a local Bot API server). Large albums as zips may hit
  this — consider splitting or hosting on cloud storage with a
  download link instead for big files.
- `catalog.json` is rebuilt manually. For a bigger catalog, consider
  swapping it for a proper database table instead of a flat file.