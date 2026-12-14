#!/usr/bin/env python3
"""
Which games arrived: their names, where they live, who made them.

    python games.py [folder]

count.py says HOW MANY new games there are. This says WHICH: it reads the top of itch.io's "newest" list and of
Steam's newest releases, as far down as the games it already knows, and keeps every new one in a file per day:

    lists/2026-12-07.json    the games first seen on that day (UTC), oldest first
    lists/index.json         which days there are, and when the list was last read

A day's file is kept for a week. It is meant to run every half hour: then it reads two or three pages of itch.io
(up to twelve when many games came) and one of Steam. itch.io answers "429 Too Many Requests" after about ten pages a second
apart, and that is respected: a run never reads more than ITCH_MOST pages and waits PAUSE seconds between them.
A page that is refused is asked for again after a minute, and a third time two minutes after that (a run waits
AGAIN_ROOM seconds like this at most); if it does not come then either, the run stops there, keeps the games it
got, and notes that it left a gap: the games between those and the ones of the run before. A later run whose own
pages all came goes back for them. A page that stays refused while going back ends that for the run.

Going back: the run works out which page the gap now begins on, from how many games it has kept since, asks for
that page, and tells from the moments of the kept games on it how much higher or lower to ask next (GAP_JUMPS
times at most). Then it reads down through the gap (GAP_MOST pages a run in all) and gives the games it finds a
moment in the stretch they arrived in. itch.io serves the list only so far down (ITCH_DEEPEST pages, about a day
of games): a gap that has sunk below that is given up at once, and so is one that cannot be found in GAP_TRIES
runs or is GAP_KEEP old. The script says so.

(How this came about. Until 13 December 2026 a refused page was asked for once more after a minute, twice a run,
and only a run that was refused nothing went back for gaps; itch.io then refused in three runs of four and the
gaps piled up. The logs of 189 runs showed on 14 December that a request comes about three times in four on an
ordinary day whatever came before it, and as often after one minute as after five: so three askings, short waits.)

The very first run has nothing to compare with. It lists only the top few pages of itch.io (the last hour or so)
and only remembers which games Steam has, without listing them. From the second run on, every game listed is one
that appeared between two reads.

What is kept of a game: its number on the site, name, address, maker, one line of description, genre, what it
runs on, and the ADDRESS of its cover picture. The picture itself stays on the site it belongs to.

When a game arrived is only known as "between the last read and this one". Inside that stretch the games keep the
order the site lists them in, spread evenly. (For the first run's games the stretch is worked out from the rate
of count.py's last day.)

Games that itch.io tags "adult", that Steam tags as sexual, or whose name or description uses such a word are
still listed and counted, but without picture and description. itch.io's tag is read from its list of the newest
adult games, at every run. When that list does not come, the next run that gets it reads further down it, and also
takes the picture and description off the games that the runs before it kept.

Needs Python 3 and nothing else. It names itself to the sites as count.py does.
"""

import csv
import glob
import html
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

from count import CSV, WAIT, again_in, fetch

KEEP_DAYS = 7
ITCH = 'https://itch.io/games/newest?page=%d&format=json'        # {"page": 2, "num_items": 36, "content": "<div ...>"}
ITCH_ADULT = 'https://itch.io/games/newest/tag-adult?page=%d&format=json'   # the newest games itch.io itself tags "adult"
ADULT_BEHIND = 2                # pages of that list to read when the run before could not read it (else one)
# (On 2026-12-08 none of the 108 newest games on that list was among the 3,296 games kept from the plain "newest" list,
# though their numbers are as new: it seems itch.io leaves adult games out of the plain list for a visitor who is not
# signed in. The list is still read, in case that changes.)
ITCH_FEED = 'https://itch.io/games/newest.xml'                     # the same list as RSS: see try_feed
ITCH_MOST = 12                  # pages in one run: 432 games. Every half hour, that is room for about 20,000 a day.
ITCH_FIRST = 5                  # pages in the first run
PER_PAGE = 36                   # games on one page of itch.io's list
ITCH_DEEPEST = 121              # the last page of the list that itch.io serves (seen on 14 December 2026: page 122 comes empty)
GAP_MOST = 6                    # pages a run may read to close gaps that earlier runs left
GAP_JUMPS = 4                   # ...of which so many to find the page a gap begins on
GAP_TRIES = 8                   # runs that may look for one gap
GAP_KEEP = 2 * 86400            # seconds after which a gap is given up. (By then it lies below ITCH_DEEPEST on any day so far.)
PAUSE = 6.0                     # seconds between two pages of itch.io (a second apart, it refuses the tenth)
AGAIN_WAITS = (60, 120)         # seconds itch.io is left alone before a refused page is asked for a second and a third time
AGAIN_ROOM = 600                # seconds one run may wait like that in all (it must be over well before the next one starts)
STEAM = ('https://store.steampowered.com/search/results/?query&start=%d&count=100'
         '&sort_by=Released_DESC&category1=998&infinite=1&l=english')
STEAM_MOST = 6

# Steam's tags for games whose pictures do not belong on a page for everyone, and words that say the same.
STEAM_ADULT = {12095, 9130, 6650, 24904}        # Sexual Content, Hentai, Nudity, NSFW
ADULT_WORDS = re.compile(r'\b(nsfw|18\+|adults?|hentai|erotic\w*|porn\w*|sex\w*|nud(e|ity)|futa\w*|lewd|xxx|r-?18|fetish\w*)(?!\w)', re.I)

CELL = re.compile(r'(?=<div[^>]*\bdata-game_id="\d+"[^>]*\bclass="game_cell\b|<div[^>]*\bclass="game_cell\b[^>]*\bdata-game_id="\d+")')
ITCH_ADDRESS = re.compile(r'^https://[a-z0-9-]+\.itch\.io/[A-Za-z0-9._~%-]+$')
ITCH_PICTURE = re.compile(r'^https://img\.itch\.zone/[A-Za-z0-9._~%/=+-]+$')
STEAM_PICTURE = re.compile(r'^https://[a-z0-9.-]+\.steamstatic\.com/[A-Za-z0-9._~%/=+?&-]+$')
PLATFORMS = (('web_flag', 'web'), ('icon-windows8', 'windows'), ('icon-apple', 'mac'), ('icon-tux', 'linux'), ('icon-android', 'android'))


def words(text, most):
    """Plain text out of a piece of a page: no tags, no entities, one line, not longer than "most"."""
    text = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]*>', ' ', text or ''))).strip()
    return text if len(text) <= most else text[:most - 1].rstrip() + '…'


def first(pattern, text):
    found = re.search(pattern, text, flags=re.S)
    return found.group(1) if found else ''


def itch_page(page, address=None):
    """The games on one page of itch.io's newest list, newest first. None if the page could not be read."""
    text = fetch(address or ITCH % page)
    try:
        content = json.loads(text)['content'] if text else None
    except (ValueError, KeyError, TypeError):
        content = None
    if content is None:
        print('   itch.io did not give page %d.' % page)
        return None
    games = []
    for cell in CELL.split(content)[1:]:
        number = first(r'data-game_id="(\d+)"', cell)
        address = html.unescape(first(r'class="title game_link"[^>]*href="([^"]+)"', cell) or first(r'href="([^"]+)"[^>]*class="title game_link"', cell))
        name = words(first(r'class="title game_link"[^>]*>(.*?)</a>', cell), 90)
        if not number or not name or not ITCH_ADDRESS.match(address):
            continue                                     # (not a game's cell, or an address that is not a game's page)
        game = {'s': 'itch', 'id': int(number), 'n': name, 'u': address}
        maker = words(first(r'<div class="game_author">(.*?)</div>', cell), 50)
        line = words(first(r'<div class="game_text"[^>]*>(.*?)</div>', cell), 140)
        genre = words(first(r'<div class="game_genre">(.*?)</div>', cell), 30)
        picture = html.unescape(first(r'data-lazy_src="([^"]+)"', cell))
        runs = [what for mark, what in PLATFORMS if mark in cell]
        if maker: game['m'] = maker
        if genre: game['g'] = genre
        if runs: game['p'] = runs
        if ADULT_WORDS.search(' '.join((name, line, genre))):
            game['a'] = 1
        else:
            if line: game['x'] = line
            if ITCH_PICTURE.match(picture): game['c'] = picture
        games.append(game)
    return games


again_room = AGAIN_ROOM


def itch_page_again(page, address=None):
    """itch_page, and when the page does not come: leave itch.io alone for a while and ask once more, twice at most."""
    global again_room
    games = itch_page(page, address)
    for least in AGAIN_WAITS:
        if games is not None:
            break
        wait = again_in(least)
        if wait > again_room:                            # this run has waited long enough
            break
        again_room -= wait
        print('   Asking once more in %d seconds.' % wait)
        time.sleep(wait)
        games = itch_page(page, address)
    return games


def try_feed():
    """A trial, begun on 2026-12-08: when itch.io refuses a page of the list, does it still give the list as RSS?
    One asking, and only the answer goes into the log. Nothing is read from the feed yet."""
    time.sleep(PAUSE)
    text = fetch(ITCH_FEED)
    print('   Trial: the RSS form of the list %s.' % ('came, with %d games' % text.count('<item>') if text else 'did not come either'))


def steam_page(page):
    """The games on one page of Steam's newest releases: (game, release day). None if it could not be read."""
    text = fetch(STEAM % (page * 100))
    try:
        rows = json.loads(text)['results_html'] if text else None
    except (ValueError, KeyError, TypeError):
        rows = None
    if rows is None:
        print('   Steam did not give page %d.' % (page + 1))
        return None
    games = []
    for row in re.split(r'(?=<a\b[^>]*\bdata-ds-appid=")', rows)[1:]:
        number = first(r'data-ds-appid="(\d+)"', row)
        name = words(first(r'<span class="title">(.*?)</span>', row), 90)
        released = None
        for form in ('%d %b, %Y', '%b %d, %Y'):
            try:
                released = datetime.strptime(words(first(r'search_released[^>]*>(.*?)<', row), 30), form).date()
                break
            except ValueError:
                pass
        if not number or not name or not released:
            continue                                     # (a bundle, or "Coming soon": not a game with a release day)
        game = {'s': 'steam', 'id': int(number), 'n': name}
        tags = {int(n) for n in re.findall(r'\d+', first(r'data-ds-tagids="\[([^\]]*)\]"', row))}
        picture = html.unescape(first(r'<div class="search_capsule"><img src="([^"]+)"', row))
        runs = [what for mark, what in (('platform_img win', 'windows'), ('platform_img mac', 'mac'), ('platform_img linux', 'linux')) if mark in row]
        if runs: game['p'] = runs
        if tags & STEAM_ADULT or ADULT_WORDS.search(name): game['a'] = 1
        elif STEAM_PICTURE.match(picture): game['c'] = picture
        games.append((game, released))
    return games


def new_on_itch(known, most):
    """The games on itch.io that are not known yet, newest first; how many pages; did it get down to known games?"""
    found, seen = [], set(known)
    for page in range(1, most + 1):
        if page > 1:
            time.sleep(PAUSE)
        games = itch_page_again(page)
        if games is None:                                # refused every time, or not answering: leave the rest for the next run
            try_feed()
            return found, page - 1, False
        fresh = [g for g in games if g['id'] not in seen]
        seen.update(g['id'] for g in fresh)
        found.extend(fresh)
        if not fresh:                                    # a whole page of games we have: that is where we were
            return found, page, True
    return found, most, False


def adult_on_itch(pages):
    """The numbers of the newest games that itch.io itself tags "adult", from that many pages; and: did they all come?"""
    found = set()
    for page in range(1, pages + 1):
        time.sleep(PAUSE)
        games = itch_page_again(page, ITCH_ADULT % page)
        if games is None:
            return found, False
        found.update(g['id'] for g in games)
        if not games:
            break
    return found, True


def new_on_steam(known, today):
    """The games on Steam released today or yesterday that are not known yet."""
    found, seen = [], set(known)
    for page in range(STEAM_MOST):
        time.sleep(WAIT)
        games = steam_page(page)
        if not games:
            break
        recent = [g for g, released in games if released >= today - timedelta(days=1) and g['id'] not in seen]
        seen.update(g['id'] for g in recent)
        found.extend(recent)
        if min(released for _, released in games) < today - timedelta(days=1) or not recent:
            break
    return found


def close_gap(gap, kept, allowed, now):
    """Games an earlier run missed. On itch.io's list they lie below the games kept since that run's last read
    (gap['from']) and above the games kept before it. "kept": every game of itch.io that is in the lists. "now":
    this run's moment, in seconds.
    Gives (the missed games that were found, newest first; other games not kept that lie higher up, each with the
    moment of the kept game below it; is the gap closed?; how many pages were read; has the gap sunk below the last
    page that itch.io serves?).
    A long gap takes several runs: each finds the next part. gap['off'] says where the next run should begin to
    look. OSError: itch.io refused a page.

    The list is newest first, but not strictly: a few games turn up late among older ones, and now and then an old
    game sits among new ones. So "after the gap" and "before the gap" are told by most of the kept games near a
    place, never by a single one."""
    when = {g['id']: g['t'] for g in kept}
    above = sum(1 for t in when.values() if t > gap['from'])     # as far as is known, so many games lie above the gap
    if above // PER_PAGE + 1 > ITCH_DEEPEST:                     # (missed games lie above it too: it is deeper still)
        return [], [], False, 0, True
    read = {}

    def page(n):                                         # False: this run may read no more pages
        if n in read:
            return True
        if len(read) >= allowed:
            return False
        time.sleep(PAUSE)
        games = itch_page_again(n)
        if games is None:
            raise OSError('itch.io did not give page %d' % n)
        read[n] = games
        return True

    def most(games):                                     # True: most kept games here are from after the gap. False: from before. None: none kept
        sides = [when[g['id']] > gap['from'] for g in games if g['id'] in when]
        return None if not sides else sum(sides) * 2 > len(sides) or (sum(sides) * 2 == len(sides) and sides[0])

    def moment(games, after):                            # of the kept games on a page: the oldest from after the gap began, or the newest from before
        times = [when[g['id']] for g in games if g['id'] in when and (when[g['id']] > gap['from']) == after]
        return (min(times) if after else max(times)) if times else None

    # 1. Which page does the gap begin on? Above it the pages are mostly games kept since. "lo": the lowest such page
    #    seen. "hi": the highest page seen that is not one (games from before the gap, games not kept, or no games
    #    at all: the end of the list). Each page read says how much higher or lower the next should be.
    lo, lo_t, hi, hi_t = 0, None, ITCH_DEEPEST + 1, None
    guess = (above + gap.get('off', 0)) // PER_PAGE + 1
    jumps = 0
    while hi - lo > 3 and jumps < GAP_JUMPS:              # (two pages between them or fewer: reading down gets there as fast)
        guess = min(max(guess, lo + 1), hi - 1)
        if not page(guess):
            break
        jumps += 1
        if most(read[guess]) is True:
            lo, lo_t = guess, moment(read[guess], True)
        else:
            hi, hi_t = guess, moment(read[guess], False)
        age = max(1.0, now - gap['from'])
        if lo and hi_t is not None:                      # between two pages whose moments are known: in proportion
            guess = lo + round((hi - lo) * (lo_t - gap['from']) / max(1.0, lo_t - hi_t))
        elif lo:                                         # the list grows evenly: so many pages for so much time
            guess = int(lo * age / max(60.0, now - lo_t)) + 1
        elif hi_t is not None:
            guess = int(hi * age / max(60.0, now - hi_t))
        else:                                            # a page without a kept game, and none above it seen yet: a little higher
            guess = hi - 3
    gap['off'] = (min(max(guess, lo, 1), max(hi - 1, 1)) - 1) * PER_PAGE - above     # the next run begins to look there
    if not lo or hi - lo - 1 > allowed - len(read):      # not found yet, or too far above it to read down to it in this run
        return [], [], False, len(read), False

    # 2. Down from there, to a page that is mostly from before the gap.
    first = last = lo
    while read[last] and most(read[last]) is not False:
        if not page(last + 1):
            break
        last += 1
    gone = not read[last]                                # an empty page: the list ends here, the rest of the gap lies beyond it
    row, seen = [], set()                                # those pages as one row (the list moves while it is read: no game twice)
    for n in range(first, last + 1):
        for game in read[n]:
            if game['id'] not in seen:
                seen.add(game['id'])
                row.append(game)
    missed, others, open_end = [], [], False
    for i, game in enumerate(row):
        if game['id'] in when:
            continue
        up = most([g for g in reversed(row[:i]) if g['id'] in when][:5])
        below = [g for g in row[i + 1:] if g['id'] in when][:5]
        down = most(below)
        if up is False:                                  # below the gap: it belongs to an older stretch, which has its own turn
            continue
        if down is True:                                 # above the gap, among games kept later: it turned up late
            others.append(dict(game, t=when[below[0]['id']]))
        else:
            missed.append(game)
            open_end = down is None                      # (nothing kept below it in these pages: the gap goes on)
    whole = most(read[last]) is False and not open_end
    if gone:                                             # (games not kept on the last page may as well be newer ones that
        missed = []                                      # were never kept: without a kept game below them, nothing tells)
    if not missed and not others and not whole:
        gap['off'] = last * PER_PAGE - above              # only kept games so far. Next time: begin one page lower
    return missed, others, whole, len(read), gone


def spread(games, start, end):
    """Give each game a moment between "start" and "end": the list is newest first, so the first is the latest."""
    span = (end - start).total_seconds()
    for k, game in enumerate(games):
        game['t'] = int((end - timedelta(seconds=span * (k + .5) / len(games))).timestamp())


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else 'lists'
    os.makedirs(folder, exist_ok=True)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    oldest = (now - timedelta(days=KEEP_DAYS - 1)).strftime('%Y-%m-%d')

    days, index = {}, {}
    for path in glob.glob(os.path.join(folder, '[0-9]*.json')):
        day = os.path.basename(path)[:-5]
        if day < oldest:
            os.remove(path)                              # older than a week
            continue
        with open(path, encoding='utf-8') as f:
            days[day] = json.load(f)['games']
    try:
        with open(os.path.join(folder, 'index.json'), encoding='utf-8') as f:
            index = json.load(f)
    except (OSError, ValueError):
        pass
    known = {site: {g['id'] for games in days.values() for g in games if g['s'] == site} for site in ('itch', 'steam')}
    known['steam'].update(index.get('steam_before', []))   # the games Steam had when the list began

    gaps = index.get('gaps', [])                             # stretches of games that earlier runs missed: [{'from', 'to'}]
    last = datetime.fromtimestamp(index['read'], timezone.utc) if index.get('read') else None
    starting = last is None
    itch, pages, reached = new_on_itch(known['itch'], ITCH_FIRST if starting else ITCH_MOST)
    behind = index.get('adult_read') != index.get('read')    # the run before could not read which games are tagged "adult"
    adult, adult_came = adult_on_itch(ADULT_BEHIND if behind else 1) if pages else (set(), False)
    steam = new_on_steam(known['steam'], now.date())
    print('itch.io   %s new games in %d pages' % (format(len(itch), ','), pages))
    print('Steam     %s new games' % format(len(steam), ','))
    if starting and not itch:
        print('Nothing could be read, so no list was begun.')
        return 1
    if not starting and not pages and not steam:
        print('Nothing could be read: the files stay as they were.')
        return 0
    if not starting and pages and not reached:
        print('   The read did not get down to the games of the last run (%s): some in between are missing.' % last.strftime('%d %b %H:%M UTC'))
    # the games itch.io tags "adult": those of this run, and those a run before kept when it could not read the tag
    earlier = [g for games in days.values() for g in games if g['s'] == 'itch' and g['id'] in adult and not g.get('a')]
    for game in [g for g in itch if g['id'] in adult] + earlier:
        game['a'] = 1
        game.pop('c', None)
        game.pop('x', None)
    if earlier:
        print('   %d games of earlier runs are tagged "adult": their pictures and descriptions are taken off.' % len(earlier))
    if pages and not adult_came:
        print('   The list of games tagged "adult" did not come%s. The next run reads further down it.' % (' whole' if adult else ''))

    since = last
    if starting:                                         # no earlier read: how long ago did the oldest of these arrive?
        a_day = 3300                                     # (count.py's last "all_day" says how many come in 24 hours)
        try:
            with open(CSV, encoding='utf-8', newline='') as f:
                a_day = [int(r['all_day']) for r in csv.DictReader(f) if (r.get('all_day') or '').isdigit()][-1]
        except (OSError, IndexError):
            pass
        since = now - timedelta(hours=24.0 * len(itch) / a_day)
        index = {'first_read': int(now.timestamp()), 'from': int(since.timestamp()), 'steam_before': sorted(g['id'] for g in steam)}
        steam = []                                       # Steam's games of before the first read: known, not listed

    for games in (itch, steam):
        if games:
            spread(games, since, now)
    for game in itch + steam:
        days.setdefault(datetime.fromtimestamp(game['t'], timezone.utc).strftime('%Y-%m-%d'), []).append(game)

    # The gaps that earlier runs left. When all of this run's own pages came in the end: go back for their games, the newest gap first.
    # (An older gap waits until the newer one is closed: a page without a kept game is then its own, or an older gap's.)
    for gap in [g for g in gaps if now.timestamp() - g['to'] > GAP_KEEP or g.get('tries', 0) >= GAP_TRIES]:
        gaps.remove(gap)
        print('   The gap of %s is given up: its games stay missing.' % datetime.fromtimestamp(gap['to'], timezone.utc).strftime('%d %b %H:%M UTC'))
    kept = [g for games in days.values() for g in games if g['s'] == 'itch']
    sunk = [g for g in gaps if sum(1 for k in kept if k['t'] > g['from']) // PER_PAGE + 1 > ITCH_DEEPEST]
    for gap in sunk:                                     # (so many games kept since: it lies below the last page)
        gaps.remove(gap)
    if sunk:
        newest = datetime.fromtimestamp(max(g['to'] for g in sunk), timezone.utc).strftime('%d %b %H:%M UTC')
        print('   The gap of %s is given up: it lies below the last page that itch.io serves.' % newest if len(sunk) == 1 else
              '   %d gaps, the newest of %s, are given up: they lie below the last page that itch.io serves.' % (len(sunk), newest))
    if gaps and reached and adult_came:
        allowed = GAP_MOST
        for gap in sorted(gaps, key=lambda g: -g['from']):
            if allowed <= 0:
                break
            start, end = (datetime.fromtimestamp(gap[key], timezone.utc) for key in ('from', 'to'))
            try:
                missed, others, whole, used, gone = close_gap(gap, kept, allowed, now.timestamp())
            except OSError as why:
                print('   %s: the gaps wait for another run.' % why)
                break
            allowed -= used
            if missed:                                   # They arrived in the same stretch as the games that run did keep:
                there = sorted((g for g in kept if gap['from'] < g['t'] <= gap['to']), key=lambda g: -g['t'])
                spread(there + missed, start, end)       # share the stretch out among all of them.
            kept.extend(missed + others)
            days.setdefault(end.strftime('%Y-%m-%d'), []).extend(missed + others)
            if others:
                print('   %d games that turned up late, higher in the list, are kept too.' % len(others))
            if gone:                                     # itch.io serves the list no further down: this gap and every older one
                sunk = [g for g in gaps if g['from'] <= gap['from']]
                for old in sunk:
                    gaps.remove(old)
                print('   The gap of %s is given up: it lies below the last page that itch.io serves.%s'
                      % (end.strftime('%d %b %H:%M UTC'), ' %d older gaps go with it.' % (len(sunk) - 1) if len(sunk) > 1 else ''))
                break
            if whole:
                gaps.remove(gap)
                print('   Closed the gap of %s: %d games, in %d pages.' % (end.strftime('%d %b %H:%M UTC'), len(missed), used))
                continue
            if missed or others:
                print('   The gap of %s: %d of its games found in %d pages. The next run goes on from there.' % (end.strftime('%d %b %H:%M UTC'), len(missed), used))
            else:
                gap['tries'] = gap.get('tries', 0) + 1
                print('   The gap of %s was not found in %d pages. The next run looks from there.' % (end.strftime('%d %b %H:%M UTC'), used))
            break                                        # (an older gap waits until this one is closed)
    if not starting and pages and not reached:               # (the gap this run left itself)
        gaps.append({'from': int(last.timestamp()), 'to': int(now.timestamp())})

    everything = [g for games in days.values() for g in games]      # each game under its day (a closed gap moves some to another moment)
    for day in days:
        days[day] = []
    for game in everything:
        days.setdefault(datetime.fromtimestamp(game['t'], timezone.utc).strftime('%Y-%m-%d'), []).append(game)
    for day in [d for d in days if not days[d]]:
        del days[day]
        if os.path.exists(os.path.join(folder, day + '.json')):
            os.remove(os.path.join(folder, day + '.json'))
    for day, games in days.items():
        games.sort(key=lambda g: g['t'])
        with open(os.path.join(folder, day + '.json'), 'w', encoding='utf-8', newline='\n') as f:
            json.dump({'day': day, 'games': games}, f, ensure_ascii=False, separators=(',', ':'))
    young = now.timestamp() - (index.get('first_read') or 0) < 3 * 86400
    index = {
        'read': int(now.timestamp()),                    # when the lists were last read
        'adult_read': int(now.timestamp()) if adult_came else index.get('adult_read'),     # ...and itch.io's "adult" tags
        'from': index.get('from'),                       # the moment the list begins at
        'first_read': index.get('first_read'),           # the first read: the hours of its games are worked out, not seen
        'steam_before': index.get('steam_before', []) if young else [],
        'gaps': gaps,                                    # stretches of itch.io's games that were missed and not yet found
        'days': [{'day': day, 'games': len(days[day])} for day in sorted(days)],
    }
    with open(os.path.join(folder, 'index.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump(index, f, separators=(',', ':'))
    print('Kept in %s: %s' % (folder, ', '.join('%s (%s)' % (d['day'], format(d['games'], ',')) for d in index['days'])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
