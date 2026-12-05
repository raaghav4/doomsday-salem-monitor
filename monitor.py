
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BOOKING_URL = (
    "https://in.bookmyshow.com/movies/salem/avengers-doomsday/"
    "buytickets/ET00526291/20261217"
    "?etCodes=ET00526291&language=tamil&refEventCode=ET00526291"
)

MOVIE = "Avengers: Doomsday"
RELEASE_DATE = "2026-12-17"

OUT = Path("docs/status.json")
STATE = Path("state.json")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
}


def send_telegram(message):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        print("Telegram secrets are missing.")
        return

    response = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={
            "chat_id": chat_id,
            "text": message,
            "disable_web_page_preview": True,
        },
        timeout=20,
    )
    response.raise_for_status()
    print("Telegram notification sent.")


def extract_times(value):
    """Find time-like values inside structured page data."""
    text = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value

    pattern = (
        r"\b(?:0?[1-9]|1[0-2]):[0-5]\d\s?(?:AM|PM)\b"
        r"|\b(?:[01]?\d|2[0-3]):[0-5]\d\b"
    )

    return sorted(set(re.findall(pattern, text, re.IGNORECASE)))


def find_venues(data, found):
    """Look for theatre objects containing associated showtime data."""
    if isinstance(data, dict):
        name = None

        for key in (
            "venueName",
            "cinemaName",
            "theatreName",
            "theaterName",
        ):
            if isinstance(data.get(key), str):
                name = data[key].strip()
                break

        if name:
            times = extract_times(data)

            if times:
                found[name] = sorted(set(found.get(name, []) + times))

        for value in data.values():
            find_venues(value, found)

    elif isinstance(data, list):
        for item in data:
            find_venues(item, found)


def read_bookmyshow():
    response = requests.get(
        BOOKING_URL,
        headers=HEADERS,
        timeout=30,
    )

    print("BookMyShow HTTP status:", response.status_code)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    found = {}

    # Inspect structured JSON embedded in the page.
    for script in soup.find_all("script"):
        content = script.string or script.get_text()

        if not content:
            continue

        content = content.strip()

        if not content.startswith(("{", "[")):
            continue

        try:
            data = json.loads(content)
            find_venues(data, found)
        except (json.JSONDecodeError, TypeError):
            continue

    # Inspect JSON-LD separately.
    for script in soup.find_all(
        "script", type="application/ld+json"
    ):
        try:
            data = json.loads(script.string or script.get_text())
            find_venues(data, found)
        except (json.JSONDecodeError, TypeError):
            continue

    return found


def main():
    now = datetime.now(timezone.utc).isoformat()

    status = {
        "updated_at": now,
        "movie": MOVIE,
        "release_date": RELEASE_DATE,
        "city": "Salem",
        "status": "unknown",
        "venues_discovered": 0,
        "venues_checked": [],
        "bookings": [],
        "errors": [],
        "source": BOOKING_URL,
    }

    try:
        venues = read_bookmyshow()

        status["venues_discovered"] = len(venues)

        for name, times in sorted(venues.items()):
            status["venues_checked"].append({
                "name": name,
                "showtimes": times,
                "result": "booking_listed",
            })

            status["bookings"].append({
                "theatre": name,
                "date": RELEASE_DATE,
                "showtimes": times,
                "url": BOOKING_URL,
            })

        if status["bookings"]:
            status["status"] = "booking_listed"
        else:
            status["status"] = "unknown"
            status["errors"].append(
                "The page loaded, but no verified theatre/showtime "
                "data was found in its embedded structured data."
            )

    except requests.HTTPError as exc:
        status["status"] = "unknown"
        status["errors"].append(str(exc))

    except Exception as exc:
        status["status"] = "unknown"
        status["errors"].append(
            f"{type(exc).__name__}: {exc}"
        )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(status, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    old = {}

    if STATE.exists():
        try:
            old = json.loads(STATE.read_text(encoding="utf-8"))
        except Exception:
            old = {}

    previous = set(old.get("alerted", []))
    current = set()

    for booking in status["bookings"]:
        key = (
            f"{booking['theatre']}|"
            f"{booking['date']}|"
            f"{','.join(booking['showtimes'])}"
        )
        current.add(key)

    new_bookings = current - previous

    if new_bookings:
        lines = [
            "🎬 AVENGERS: DOOMSDAY",
            "📍 SALEM — BOOKING LISTED",
            "",
        ]

        for booking in status["bookings"]:
            key = (
                f"{booking['theatre']}|"
                f"{booking['date']}|"
                f"{','.join(booking['showtimes'])}"
            )

            if key in new_bookings:
                lines.append(f"🏢 {booking['theatre']}")
                lines.append(
                    "🕒 " + ", ".join(booking["showtimes"])
                )
                lines.append("🎟️ " + BOOKING_URL)
                lines.append("")

        send_telegram("\n".join(lines))

    # Notify if the checker cannot verify the page.
    elif (
        status["status"] == "unknown"
        and old.get("status") != "unknown"
    ):
        send_telegram(
            "⚠️ Doomsday Salem Monitor: BookMyShow data "
            "could not be verified. Check the GitHub Actions logs."
        )

    STATE.write_text(
        json.dumps({
            "status": status["status"],
            "alerted": sorted(previous | current),
        }, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(status, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
