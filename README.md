# Avengers: Doomsday — Salem BookMyShow monitor

A starter GitHub Actions monitor that checks BookMyShow's Salem cinema directory and date-specific cinema pages, then sends Telegram alerts when the exact movie title appears in a cinema's listing. A static dashboard shows the last run and detected theatres.

## Important limitations

- BookMyShow may render data dynamically, rate-limit automated requests, or change its page structure. This project does **not** bypass CAPTCHAs, login gates, or other access controls.
- A missing title is reported as not listed only when the page request succeeds and can be read. Request failures are marked partial/unknown.
- GitHub scheduled workflows are best-effort; `*/30` does not guarantee execution at an exact minute.
- Browser notifications require the dashboard to be open and permission granted. Telegram works independently.
- The monitor checks the release date configured in the workflow (17 Dec 2026) and the following six days.

## Setup

1. Create a new **public** GitHub repository (needed for free GitHub Pages on many accounts) and upload the contents of this folder, preserving `.github/workflows/check.yml`.
2. In GitHub: **Settings → Secrets and variables → Actions → New repository secret**. Add:
   - `TELEGRAM_BOT_TOKEN` — token from your Telegram bot (keep private).
   - `TELEGRAM_CHAT_ID` — your Telegram chat ID.
3. Open **Actions**, enable workflows if GitHub asks, then run **Check Avengers Doomsday Salem bookings** once using **Run workflow**.
4. Open **Settings → Pages**. Choose **Deploy from a branch**, branch `main`, folder `/docs`, then Save.
5. Open the Pages URL GitHub gives you, click **Enable browser notifications**, and allow notifications.
6. Check the Actions run log and dashboard after the first run. If it reports `unknown` or `partial`, BookMyShow's page structure may need an update before relying on alerts.

## Telegram bot setup

1. In Telegram, open `@BotFather`, send `/newbot`, and follow its instructions.
2. Copy the bot token directly into the GitHub secret; do not post it in chats or commit it to the repository.
3. Open your new bot and press **Start**.
4. To get your chat ID, use a trusted Telegram bot such as `@userinfobot`, or call Telegram's `getUpdates` endpoint privately after sending your bot a message. Put the numeric chat ID into the GitHub secret.

## Local test on Windows

Install Python 3.11+ then run in PowerShell from this folder:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:TELEGRAM_BOT_TOKEN = "your-token"
$env:TELEGRAM_CHAT_ID = "your-chat-id"
python monitor.py
```

Do not share or commit your token. Remove it from your shell history if you accidentally paste it somewhere public.
