"""Reads Steam's history once: how many games were released on each day since 2022. Writes data/steam-days.csv.

    python backfill-steam.py

This is a ONE-OFF. It was run once, on 2026-12-07, from a home computer, and its result is kept in the repository.
The daily script (count.py) adds each new day after that. Do not put this in a scheduled job.

How: Steam's own search, sorted newest first, gives every game its release date, 100 games a page. The script
walks back page by page, 1.5 seconds apart (about 900 pages to reach the start of 2022), and counts the games on
each date. It remembers where it was (data/steam-backfill-state.json, not kept in the repository), so if it is
stopped, or Steam stops answering, running it again carries on from there instead of starting over.

What the numbers are: the games that are on Steam TODAY, by the release date Steam shows for them. A game that
was taken off the store since is not in the list, so old months are a little lower than they really were.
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
from datetime import date, datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'data', 'steam-days.csv')
STATE = os.path.join(HERE, 'data', 'steam-backfill-state.json')
STEAM = ('https://store.steampowered.com/search/results/?query&start=%d&count=100'
         '&sort_by=Released_DESC&category1=998&infinite=1&l=english')            # (category 998: games)
ROW = re.compile(r'data-ds-appid="(\d+)".*?search_released[^>]*>\s*([^<]*?)\s*<', re.S)
SINCE = date(2022, 1, 1)
WAIT = 1.5                                              # seconds between two pages
WHO = 'Mozilla/5.0 (compatible; new-games-counter)'     # nothing personal in it


def fetch(url):
    ask = urllib.request.Request(url, headers={'User-Agent': WHO, 'Accept-Language': 'en-US,en', 'Accept-Encoding': 'gzip'})
    with urllib.request.urlopen(ask, timeout=60) as answer:
        data = answer.read()
    if data[:2] == b'\x1f\x8b':
        data = gzip.decompress(data)
    return json.loads(data.decode('utf-8', 'replace'))


def page(start):
    """One page of the search as a list of (game number, release day or None). Tries a few times, ever more slowly."""
    for wait in (0, 10, 60, 300):
        time.sleep(wait)
        try:
            answer = fetch(STEAM % start)
            if answer.get('results_html'):
                rows = []
                for app, words in ROW.findall(answer['results_html']):
                    day = None
                    for form in ('%d %b, %Y', '%b %d, %Y'):
                        try:
                            day = datetime.strptime(words, form).date()
                            break
                        except ValueError:
                            pass                         # ("Coming soon", a bare month: not a day)
                    rows.append((app, day))
                if rows:
                    return rows
            print('   page at %d came back empty' % start)
        except (urllib.error.URLError, OSError, EOFError, ValueError) as why:
            print('   page at %d: %s' % (start, why))
    return None


def main():
    today = datetime.now(timezone.utc).date()
    state = {'start': 0, 'days': {}, 'seen': []}
    if os.path.exists(STATE):
        with open(STATE, encoding='utf-8') as f:
            state = json.load(f)
        print('Carrying on from game %d.' % state['start'])
    days, seen = state['days'], set(state['seen'])
    older = 0                                           # pages in a row that were wholly before SINCE
    while older < 2:
        rows = page(state['start'])
        if rows is None:
            print('Steam stopped answering at game %d. Run this again later: it carries on from there.' % state['start'])
            return 1
        dated = [d for _, d in rows if d]
        for app, day in rows:
            if app in seen:                              # (the list slides while we read it: a game can come by twice)
                continue
            seen.add(app)
            if day and SINCE <= day < today:             # (today is not over yet: count.py adds it tomorrow)
                days[day.isoformat()] = days.get(day.isoformat(), 0) + 1
        older = older + 1 if dated and max(dated) < SINCE else 0
        state['start'] += 100
        if state['start'] % 2000 == 0 or older >= 2:
            state['seen'] = sorted(seen)
            with open(STATE + '.new', 'w', encoding='utf-8') as f:
                json.dump(state, f)
            os.replace(STATE + '.new', STATE)
            print('%6d games read, back to %s' % (state['start'], min(dated).isoformat() if dated else '?'))
            sys.stdout.flush()
        time.sleep(WAIT)
    with open(OUT, 'w', encoding='utf-8', newline='') as f:
        table = csv.writer(f, lineterminator='\n')
        table.writerow(['date', 'games'])
        for day in sorted(days):
            table.writerow([day, days[day]])
    print('Wrote %d days to %s (%d games).' % (len(days), OUT, sum(days.values())))
    return 0


if __name__ == '__main__':
    sys.exit(main())
