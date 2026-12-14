"""Counts how many new games a few places list today, and adds one row to data/new-games.csv.

    python count.py

It runs once a day by itself (GitHub Actions, see .github/workflows/count.yml), and the page (index.html)
draws what it has gathered. It needs only Python 3, no packages. About fifteen public pages are read, a few seconds
apart, and nothing is sent. Once a day is plenty; please do not run it in a loop.

If a page cannot be fetched, or the number is not where it used to be, that cell stays empty and the script says
so. It never guesses. If nothing at all could be read (no internet), no row is added. A page that itch.io would
not give is asked for again after itch.io has been left alone for a minute, and a third time two minutes after
that (longer if itch.io asks for longer: see again_in). The day's numbers are asked for first each time.

WHAT IS COUNTED, AND WHERE IT COMES FROM

  itch.io     Its browse pages say how many games they list, in the heading, like "for Web from the last day
              (1,997 results)". Nine such pages: browser games, Windows games and all games; in the last day, the
              last 7 days, the last 30 days, and in all.
              "Last day" is the 24 hours before the script runs, not a calendar day. It counts games published
              in that time, plus a few older games that have just announced a new version. (itch does not say
              so anywhere. It is what the pages showed on 2026-12-07: of the 36 most popular games "from the last
              day", the 6 with old project numbers were 5 old drafts that had only now gone public and 1 older
              game that had posted "the new version is out" six hours before.)

  Steam       Its own search, newest first, says how many games it has and gives each one its release date.
              steam_day is how many carry YESTERDAY's date (a whole calendar day). That day also goes into
              data/steam-days.csv, which holds every day since 2022 (the older ones were read once, by
              backfill-steam.py). Games taken off the store since are not in Steam's list.

  Google Play, App Store
              42matters.com publishes how many apps were published to each store last week and last month
              (https://42matters.com/google-play-statistics-and-trends and
              https://42matters.com/ios-apple-app-store-statistics-and-trends). These are THEIR statistics, and
              they count ALL apps, not only games. The script copies those four numbers and nothing else.

  Poki, CrazyGames
              They give no dates. Their sitemaps list every game they have, so the script keeps the list it saw
              (data/seen-poki.txt, data/seen-crazy.txt) and counts the games that were not on it last time.
              "new" is so since the LAST RUN, whenever that was.

A site may answer a data centre (where GitHub runs this) differently than a home computer. If a column that
used to be full comes back empty, that is the first thing to suspect. (On 2026-12-08, the first count from there,
itch.io answered "429 Too Many Requests" for four of its nine pages, read three seconds apart. Since then its
pages are read six seconds apart, and a refused page is asked for once more. From 11 December 2026 it refused far
more often, and on 14 December the count got only two of its nine numbers. The logs of the half-hourly lists
showed that a request comes about three times in four on an ordinary day, as often after one minute as after
five: so three askings, a minute and two minutes apart, here and in games.py.)
"""
import csv
import gzip
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
CSV = os.path.join(DATA, 'new-games.csv')
STEAM_DAYS = os.path.join(DATA, 'steam-days.csv')
WAIT = 3.0                                              # seconds between two pages
ITCH_WAIT = 6.0                                         # ...and between two of itch.io's, which refuses many pages in a row
AGAIN_WAITS = (60, 120)                                 # seconds itch.io is left alone before refused pages are asked for a second and a third time
AGAIN_MOST = 600.0                                      # ...at most, when itch.io itself asks for longer (see again_in)
WHO = 'Mozilla/5.0 (compatible; new-games-counter)'     # how the script names itself. Nothing personal in it.

# ---- itch.io: the columns, and the page each one is read from
# ("newest" only sorts the list; its heading counts every game there is.)
ITCH = 'https://itch.io/games'
ITCH_PAGES = [
    ('web_day',      '/last-day/platform-web'),
    ('web_week',     '/last-7-days/platform-web'),
    ('web_month',    '/last-30-days/platform-web'),
    ('web_total',    '/newest/platform-web'),
    ('windows_day',  '/last-day/platform-windows'),
    ('windows_week', '/last-7-days/platform-windows'),
    ('all_day',      '/last-day'),
    ('all_week',     '/last-7-days'),
    ('all_total',    '/newest'),
]
ITCH_COUNT = re.compile(r'class="game_count"[^>]*>\s*\(([0-9][0-9,.]*)\s+results?\)')    # ...<nobr class="game_count"> (1,997 results)

# ---- the other places
STEAM = ('https://store.steampowered.com/search/results/?query&start=%d&count=100'
         '&sort_by=Released_DESC&category1=998&infinite=1&l=english')            # (category 998: games)
STEAM_DATE = re.compile(r'search_released[^>]*>\s*([^<]*?)\s*<')                  # ...>6 Dec, 2026<
STEAM_PAGES = 6                                         # at most this many pages of 100 to get past yesterday
STORES = [                                              # 42matters: "Last week, 24,582 apps were published to..."
    ('play', 'https://42matters.com/google-play-statistics-and-trends'),
    ('ios',  'https://42matters.com/ios-apple-app-store-statistics-and-trends'),
]
STORE_WEEK = re.compile(r'Last week, ([0-9][0-9,]*) apps were published')
STORE_MONTH = re.compile(r'Last month, ([0-9][0-9,]*) apps were added')
PORTALS = [                                             # a sitemap, and what a game's address looks like in it
    ('poki',  'https://poki.com/en/sitemaps/games.xml', re.compile(r'<loc>\s*(https://poki\.com/en/g/[^<\s]+)')),
    ('crazy', 'https://www.crazygames.com/en/sitemap',  re.compile(r'<loc>\s*(https://www\.crazygames\.com/game/[^<\s]+)')),
]
COLUMNS = (['date', 'time_utc'] + [name for name, _ in ITCH_PAGES]
           + ['steam_day', 'steam_total', 'play_week', 'play_month', 'ios_week', 'ios_month',
              'poki_total', 'poki_new', 'crazy_total', 'crazy_new'])


asked_to_wait = None            # seconds the last refusal asked us to stay away (its "Retry-After"); None if it did not say


def again_in(least):
    """How long to leave itch.io alone before a refused page is asked for once more: "least", or as long as itch.io
    asked for if that is longer, but never more than AGAIN_MOST (a run must be over before the one after next)."""
    return int(max(least, min(asked_to_wait or 0, AGAIN_MOST)))


def fetch(url):
    """The page as text, or None (and a line on the console saying why)."""
    global asked_to_wait
    try:
        ask = urllib.request.Request(url, headers={'User-Agent': WHO, 'Accept-Language': 'en-US,en', 'Accept-Encoding': 'gzip'})
        with urllib.request.urlopen(ask, timeout=60) as answer:
            data = answer.read()
        if data[:2] == b'\x1f\x8b':
            data = gzip.decompress(data)
        return data.decode('utf-8', 'replace')
    except (urllib.error.URLError, OSError, EOFError) as why:      # (no internet, a time-out, or the site said no)
        said = ''
        if isinstance(why, urllib.error.HTTPError) and why.code in (429, 503):
            asked_to_wait = None                        # A refusal may say when to come back: seconds, or a date.
            after = (why.headers.get('Retry-After') or '').strip() if why.headers else ''
            try:
                asked_to_wait = max(0.0, float(after))
            except ValueError:
                try:
                    asked_to_wait = max(0.0, (parsedate_to_datetime(after) - datetime.now(timezone.utc)).total_seconds())
                except (TypeError, ValueError):
                    pass
            said = ' (it says: come back in %d seconds)' % asked_to_wait if asked_to_wait is not None else ' (it does not say when to come back)'
        print('   could not fetch %s: %s%s' % (url, why, said))
        return None


def number(text):
    return int(text.replace(',', '').replace('.', ''))


def itch(pages=ITCH_PAGES):
    """The number in the heading of each of itch's browse pages."""
    out = {}

    def read(name, page):                               # True if the page came (with or without a number in it)
        text = fetch(ITCH + page)
        found = ITCH_COUNT.search(text) if text else None
        if text and not found:
            print('   no "(N results)" in the heading of %s. Has itch changed the page?' % (ITCH + page))
        out[name] = number(found.group(1)) if found else None
        return text is not None

    refused = []
    for i, (name, page) in enumerate(pages):
        if i:
            time.sleep(ITCH_WAIT)
        if not read(name, page):
            refused.append((name, page))
    for least in AGAIN_WAITS:                           # twice more, some minutes apart; the day's numbers first (the page's big number rests on them)
        if not refused:
            break
        wait = again_in(least)
        print('   itch.io: %d of %d pages did not come. Asking once more in %d seconds.' % (len(refused), len(pages), wait))
        refused.sort(key=lambda p: '/last-day' not in p[1])
        still = []
        for i, (name, page) in enumerate(refused):
            time.sleep(ITCH_WAIT if i else wait)
            if not read(name, page):
                still.append((name, page))
        refused = still
    return out


def steam(today):
    """How many games on Steam carry yesterday's date, and how many games it has in all."""
    yesterday = today - timedelta(days=1)
    out = {'steam_day': None, 'steam_total': None}
    released = 0
    for page in range(STEAM_PAGES):
        if page:
            time.sleep(WAIT)
        text = fetch(STEAM % (page * 100))
        try:
            answer = json.loads(text) if text else None
        except ValueError:
            answer = None
        if not answer or 'results_html' not in answer:
            print('   Steam did not answer as it used to (page %d).' % (page + 1))
            return out
        if not page and isinstance(answer.get('total_count'), int):
            out['steam_total'] = answer['total_count']
        days = []
        for words in STEAM_DATE.findall(answer['results_html']):
            for form in ('%d %b, %Y', '%b %d, %Y'):
                try:
                    days.append(datetime.strptime(words, form).date())
                    break
                except ValueError:
                    pass                                 # ("Coming soon", a bare month: not a day)
        if not days:
            print('   no release dates on Steam\'s page %d. Has Steam changed the page?' % (page + 1))
            return out
        released += sum(1 for d in days if d == yesterday)
        if min(days) < yesterday:                        # the list has gone past yesterday: that was all of it
            out['steam_day'] = released
            keep_steam_day(yesterday.isoformat(), released)
            return out
    print('   %d pages of Steam did not get past yesterday: steam_day left empty.' % STEAM_PAGES)
    return out


def keep_steam_day(day, games):
    """Put one day into data/steam-days.csv (the long list of days that the page draws Steam's curve from)."""
    days = {}
    if os.path.exists(STEAM_DAYS):
        with open(STEAM_DAYS, encoding='utf-8', newline='') as f:
            days = {row['date']: row['games'] for row in csv.DictReader(f)}
    days[day] = games
    with open(STEAM_DAYS, 'w', encoding='utf-8', newline='') as f:
        table = csv.writer(f, lineterminator='\n')
        table.writerow(['date', 'games'])
        for d in sorted(days):
            table.writerow([d, days[d]])


def stores():
    """Apps published to Google Play and to the App Store last week and last month, as 42matters says."""
    out = {}
    for i, (name, url) in enumerate(STORES):
        if i:
            time.sleep(WAIT)
        page = fetch(url)
        words = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', page)) if page else ''
        for column, shape in ((name + '_week', STORE_WEEK), (name + '_month', STORE_MONTH)):
            found = shape.search(words)
            out[column] = number(found.group(1)) if found else None
            if page and not found:
                print('   no "%s" sentence on %s. Has the page changed?' % (column, url))
    return out


def portals():
    """How many games Poki and CrazyGames list, and how many of them were not listed at the last run."""
    out = {}
    for i, (name, url, shape) in enumerate(PORTALS):
        if i:
            time.sleep(WAIT)
        out[name + '_total'] = out[name + '_new'] = None
        page = fetch(url)
        games = set(shape.findall(page)) if page else set()
        if not games:
            if page:
                print('   no games in %s. Has the sitemap changed?' % url)
            continue                                     # (the list of last time is kept as it is)
        out[name + '_total'] = len(games)
        seen = os.path.join(DATA, 'seen-%s.txt' % name)
        if os.path.exists(seen):
            with open(seen, encoding='utf-8') as f:
                before = set(line.strip() for line in f if line.strip())
            out[name + '_new'] = len(games - before)
            print('   %s: %d new since the last run, %d gone' % (name, len(games - before), len(before - games)))
        with open(seen, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(sorted(games)) + '\n')
    return out


def main():
    now = datetime.now(timezone.utc)
    found = {}
    for i, place in enumerate((itch, lambda: steam(now.date()), stores, portals)):
        if i:
            time.sleep(WAIT)
        found.update(place())
    row = {'date': now.strftime('%Y-%m-%d'), 'time_utc': now.strftime('%H:%M')}
    for name in COLUMNS[2:]:
        n = found.get(name)
        row[name] = '' if n is None else n
        print('%-13s %s' % (name, 'nothing' if n is None else format(n, ',')))
    if all(row[name] == '' for name in COLUMNS[2:]):
        print('Nothing could be read, so no row was added to %s.' % CSV)
        return 1
    rows = []
    if os.path.exists(CSV) and os.path.getsize(CSV):       # (rows from before a column existed get an empty cell there)
        with open(CSV, encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))
    rows.append(row)
    with open(CSV, 'w', encoding='utf-8', newline='') as f:
        table = csv.DictWriter(f, fieldnames=COLUMNS, restval='', extrasaction='ignore', lineterminator='\n')
        table.writeheader()
        table.writerows(rows)
    missing = [name for name in COLUMNS[2:] if row[name] == '']
    print('Added a row to %s%s' % (CSV, ' (empty: ' + ', '.join(missing) + ')' if missing else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
