import json, os, re, time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

BASE = 'https://in.bookmyshow.com'
CITY_URL = 'https://in.bookmyshow.com/salem/cinemas'
MOVIE = os.getenv('MOVIE_NAME', 'Avengers: Doomsday')
RELEASE_DATE = date.fromisoformat(os.getenv('RELEASE_DATE', '2026-12-17'))
DAYS_TO_CHECK = int(os.getenv('DAYS_TO_CHECK', '7'))
OUT = Path('docs/status.json')
STATE = Path('state.json')
HEADERS = {'User-Agent': 'Mozilla/5.0 (compatible; SalemDoomsdayAvailabilityMonitor/1.0; +https://github.com/)'}


def get(url):
    r = requests.get(url, headers=HEADERS, timeout=25)
    r.raise_for_status()
    return r.text


def discover_venues(html):
    soup = BeautifulSoup(html, 'html.parser')
    found = {}
    # BookMyShow venue URLs contain the venue code as the final path segment.
    for a in soup.find_all('a', href=True):
        href = urljoin(BASE, a['href'])
        m = re.search(r'/cinemas/salem/([^/?#]+)/([A-Z0-9]{3,6})(?:[/?#]|$)', href, re.I)
        if not m:
            continue
        slug, code = m.group(1), m.group(2).upper()
        name = ' '.join(a.get_text(' ', strip=True).split())
        if not name:
            name = slug.replace('-', ' ').title()
        if code not in found:
            found[code] = {'name': name, 'slug': slug, 'code': code}
    return list(found.values())


def scan_venue(venue):
    hits, checked, errors = [], 0, []
    for offset in range(DAYS_TO_CHECK):
        show_date = RELEASE_DATE + timedelta(days=offset)
        url = f"{BASE}/cinemas/salem/{venue['slug']}/buytickets/{venue['code']}/{show_date:%Y%m%d}"
        try:
            html = get(url)
            checked += 1
            soup = BeautifulSoup(html, 'html.parser')
            text = ' '.join(soup.get_text(' ', strip=True).split())
            low = text.casefold()
            title_found = ('avengers: doomsday' in low or 'avengers doomsday' in low)
            # Do not treat generic booking controls as proof. The film title must appear
            # in the theatre's date-specific show listing.
            if title_found:
                hits.append({'date': show_date.isoformat(), 'theatre': venue['name'], 'url': url,
                             'snippet': text[max(0, low.find('avengers')-120):low.find('avengers')+260]})
        except Exception as exc:
            errors.append(f'{show_date.isoformat()}: {type(exc).__name__}')
        time.sleep(1.2)
    return hits, checked, errors


def send_telegram(message):
    token, chat_id = os.getenv('TELEGRAM_BOT_TOKEN'), os.getenv('TELEGRAM_CHAT_ID')
    if not token or not chat_id:
        print('Telegram secrets not configured; skipping message.')
        return
    resp = requests.post(f'https://api.telegram.org/bot{token}/sendMessage',
                         json={'chat_id': chat_id, 'text': message, 'disable_web_page_preview': True}, timeout=20)
    resp.raise_for_status()


def main():
    now = datetime.utcnow().replace(microsecond=0).isoformat() + 'Z'
    status = {'updated_at': now, 'movie': MOVIE, 'release_date': RELEASE_DATE.isoformat(),
              'city': 'Salem', 'status': 'unknown', 'venues_discovered': 0,
              'venues_checked': [], 'bookings': [], 'errors': []}
    try:
        directory_html = get(CITY_URL)
        venues = discover_venues(directory_html)
        status['venues_discovered'] = len(venues)
        if not venues:
            raise RuntimeError('No cinema links could be discovered from the BookMyShow Salem directory.')
        for venue in venues:
            hits, checked, errors = scan_venue(venue)
            status['venues_checked'].append({'name': venue['name'], 'dates_checked': checked,
                                             'result': 'booking_listed' if hits else ('partial' if errors else 'not_listed'),
                                             'errors': errors})
            status['bookings'].extend(hits)
        if status['bookings']:
            status['status'] = 'booking_listed'
        elif any(v['errors'] for v in status['venues_checked']):
            status['status'] = 'partial'
        else:
            status['status'] = 'not_listed'
    except Exception as exc:
        status['status'] = 'unknown'
        status['errors'].append(f'{type(exc).__name__}: {exc}')

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(status, indent=2, ensure_ascii=False), encoding='utf-8')

    old = {}
    if STATE.exists():
        try: old = json.loads(STATE.read_text(encoding='utf-8'))
        except Exception: pass
    current_keys = sorted({f"{b['theatre']}|{b['date']}|{b['url']}" for b in status['bookings']})
    previous = set(old.get('alerted', []))
    new = [b for b in status['bookings'] if f"{b['theatre']}|{b['date']}|{b['url']}" not in previous]
    if new:
        lines = [f'🎬 {MOVIE} — SALEM BOOKING LISTED', '']
        for b in new:
            lines += [f"🏢 {b['theatre']}", f"📅 {b['date']}", f"🎟️ {b['url']}", '']
        send_telegram('\n'.join(lines))
    elif old.get('status') != 'booking_listed' and status['status'] == 'booking_listed':
        send_telegram(f'🎬 {MOVIE}: BookMyShow listings detected in Salem. Open the dashboard for theatres and dates.')
    STATE.write_text(json.dumps({'status': status['status'], 'alerted': sorted(previous.union(current_keys))}, indent=2), encoding='utf-8')
    print(json.dumps(status, indent=2))

if __name__ == '__main__':
    main()
