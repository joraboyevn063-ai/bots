# Stock Study Telegram Bot

Telegram bot that fetches public stock quote data and recent Google News RSS results when asked, gives short trading education lessons, and sends a daily digest to users who opt in.

It does **not** place trades, provide guaranteed predictions, or tell users to buy or sell. Quote data comes from Yahoo Finance's public chart endpoint and may be delayed, incomplete, or unavailable. News comes from Google News RSS; open the linked article and check its date and source.

## Commands

- `/start` — help
- `/news AAPL` — latest quote and news for one or more tickers
- `/ask TSLA your question` — news and a general educational explanation
- `/learn` — next short lesson
- `/subscribe` / `/unsubscribe` — opt in or out of daily digests
- `/tickers AAPL MSFT` — set the tickers for your own digest

## Run locally

1. Install Python 3.11 or newer.
2. Create a Telegram bot using `@BotFather`. Keep the token private.
3. Copy `.env.example` to `.env` and fill in `TELEGRAM_BOT_TOKEN`.
4. In PowerShell, run:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   $env:TELEGRAM_BOT_TOKEN = "your-token"
   python bot.py
   ```

   The bot reads `.env` automatically. On a hosting service, set `TELEGRAM_BOT_TOKEN` as a secret environment variable. Do not commit a real token.

5. Open the bot in Telegram and send `/start`, then `/subscribe` to receive a daily digest at 09:00 Asia/Tashkent.

The daily digest uses AAPL and MSFT as defaults. `/tickers` changes the ticker list for that Telegram chat, and the setting persists in the local SQLite database. Subscription chat IDs are also saved locally so opting in persists across restarts. Keep the database private and delete it if you no longer want the bot to retain subscriber IDs.

## Hosting

The bot must stay running for daily messages and works through Telegram long polling. Use a trusted always-on host and set `TELEGRAM_BOT_TOKEN` and optionally `DAILY_DIGEST_TIME` there. Never paste the bot token into public repositories, chat messages, or screenshots.
