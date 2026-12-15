#!/usr/bin/env python3
"""
Does on a computer of our own what GitHub's machines did: the morning count and the lists of new games.

    python runner.py            what is due now: the morning count (in its stretch of the morning), then the lists
    python runner.py count      the count and the link picture now, kept in main
    python runner.py games      the lists now, kept on the branch "lists"
    python runner.py check      say what would be done, and whether this computer is ready for it; change nothing
    ... --no-push               do the work, but keep it here (to try it out)

It is meant to be started every half hour, at :05 and :35 UTC (Windows: Task Scheduler, with pythonw.exe so that no
window opens; elsewhere: cron). Where the clock is a whole number of hours off UTC, that is :05 and :35 local time too.

WHY. From 11 December 2026 itch.io refused most requests from GitHub's machines (on the afternoon of 14 December, 93
of 100), and the lists behind the page's squares got a fraction of the games. GitHub's machines share their addresses
with everyone else's; a computer at home asks for itch.io's pages only for itself. It reads them as gently as GitHub
did (six seconds apart, a refused page asked for at most twice more), and stops when itch.io says no.

HOW THE TWO FIT TOGETHER. The Cloudflare Worker still starts GitHub's runs at :02 and :32, and the count at 09:17 UTC.
Those runs look first: lists read by this computer in the last 40 minutes (it leaves the time in lists/runner.json),
or a row for today already there, and they do not read again, they only put the page up. So this computer reads and GitHub puts the page up; when this computer is off or
asleep, GitHub reads as before. The morning count is done here by the run at 09:05 UTC (a quarter of an hour before
GitHub's, which then finds today's row): itch's "last day" is the 24 hours before the count, so a few minutes earlier
changes nothing.

WHAT THIS COMPUTER NEEDS. Python 3, git signed in to GitHub so that it can push (the person signs in; no token is
ever written into a file here), this repository cloned, and for the link picture a Chromium browser (Edge or Chrome).
Before each run it brings the clone up to date with main, so a change pushed to the scripts is used from the next run.
Commits carry the clone's own git name and address, and the address must be GitHub's no-reply address (it ends in
users.noreply.github.com): with any other, nothing is committed.

Each run writes what it did to runner-log/<day>.txt (not kept in git). Two runs never overlap: the second one stops.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(HERE, 'data', 'new-games.csv')
LOGS = os.path.join(HERE, 'runner-log')
LOCK = os.path.join(HERE, '.runner.lock')
MARK = 'runner.json'                        # in the lists: when this computer last read them (GitHub's runs look at it)
COUNT_FROM, COUNT_TO = (9, 0), (9, 15)      # UTC: a run in this stretch does the morning count (GitHub's starts at 09:17)
LOCK_STALE = 3600                           # seconds after which a lock left by a run that died is cleared
NO_REPLY = 'users.noreply.github.com'
QUIET = {'creationflags': 0x08000000} if os.name == 'nt' else {}   # Windows: no console window for git and the scripts
                                                                   # (when Task Scheduler starts this with pythonw)

log = None


def say(text=''):
    """A line on the screen and in the day's log."""
    for line in str(text).splitlines() or ['']:
        stamped = '%s  %s' % (datetime.now(timezone.utc).strftime('%H:%M:%S'), line)
        try:
            print(stamped, flush=True)
        except UnicodeEncodeError:
            print(stamped.encode('ascii', 'replace').decode('ascii'), flush=True)
        if log:
            log.write(stamped + '\n')
            log.flush()


def git(*args, cwd=HERE, check=True):
    done = subprocess.run(['git'] + list(args), cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace', **QUIET)
    if check and done.returncode:
        raise RuntimeError('git %s: %s' % (' '.join(args), (done.stderr or done.stdout).strip()))
    return (done.stdout or '').strip()


def script(name, *args):
    """Run one of the repository's scripts; everything it says goes into the log. True if it ended well."""
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    done = subprocess.run([sys.executable, os.path.join(HERE, name)] + list(args), cwd=HERE, env=env,
                          capture_output=True, text=True, encoding='utf-8', errors='replace', **QUIET)
    say((done.stdout or '') + (done.stderr or ''))
    if done.returncode:
        say('%s ended with %d.' % (name, done.returncode))
    return done.returncode == 0


def who():
    """The clone's git name and address, if they may go into a commit; else an explanation (RuntimeError)."""
    name, email = git('config', 'user.name', check=False), git('config', 'user.email', check=False)
    if not name or not email.endswith(NO_REPLY):
        raise RuntimeError('This clone\'s git address is not GitHub\'s no-reply address (...@%s). '
                           'Set it with: git config user.email <the no-reply address>' % NO_REPLY)
    return name, email


def up_to_date():
    """Bring the clone to the newest main. It holds nothing of its own: anything else is a reason to stop."""
    if git('status', '--porcelain', '--untracked-files=no'):
        raise RuntimeError('The clone has changes of its own; it should only follow main. Nothing was done.')
    git('fetch', '-q', 'origin', 'main')
    git('checkout', '-q', 'main')
    git('merge', '-q', '--ff-only', 'origin/main')


def last_row_day():
    try:
        with open(CSV, encoding='utf-8') as f:
            rows = [line for line in f.read().splitlines() if line.strip()]
        return rows[-1].split(',')[0] if len(rows) > 1 else ''
    except OSError:
        return ''


def count_due(now):
    return COUNT_FROM <= (now.hour, now.minute) < COUNT_TO and last_row_day() != now.strftime('%Y-%m-%d')


def count(push):
    """The count and the picture, kept in main as GitHub did ("Count of <day>")."""
    say('--- the morning count')
    if not script('count.py'):
        return False
    if not script('make-share-image.py'):
        say('The picture could not be drawn: the one of the day before stays.')
    git('add', 'data', 'share.png')
    if not git('diff', '--cached', '--name-only'):
        say('Nothing new to keep.')
        return True
    git('commit', '-q', '-m', 'Count of %s' % datetime.now(timezone.utc).strftime('%Y-%m-%d'))
    if not push:
        say('Kept here only (--no-push). To take it back: git reset --hard origin/main')
        return True
    for attempt in (1, 2):
        try:
            git('push', '-q', 'origin', 'HEAD:main')
            say('The count is kept in main; GitHub puts the page up.')
            return True
        except RuntimeError as why:
            if attempt == 2:
                raise
            say('Main moved on while counting (%s). Once more on top of it.' % why)
            git('pull', '-q', '--rebase', 'origin', 'main')


def games(push):
    """The lists: from the branch "lists", through games.py, back to it as its one commit (as GitHub did)."""
    say('--- the lists of new games')
    name, email = who()
    work = tempfile.mkdtemp(prefix='game-flood-lists-')
    try:
        if subprocess.run(['git', 'fetch', '-q', 'origin', 'lists'], cwd=HERE, capture_output=True, **QUIET).returncode == 0:   # (one commit)
            for file in git('ls-tree', '--name-only', 'FETCH_HEAD').splitlines():
                data = subprocess.run(['git', 'show', 'FETCH_HEAD:' + file], cwd=HERE, capture_output=True, check=True, **QUIET).stdout
                with open(os.path.join(work, file), 'wb') as f:
                    f.write(data)
        index = os.path.join(work, 'index.json')
        before = open(index, 'rb').read() if os.path.exists(index) else None
        if not script('games.py', work):
            return False
        if not os.path.exists(index) or open(index, 'rb').read() == before:
            say('Nothing could be read: the lists stay as they are, and GitHub reads at its next run.')
            return True
        with open(os.path.join(work, MARK), 'w', encoding='utf-8', newline='\n') as f:
            json.dump({'read': int(time.time()), 'by': 'runner.py, on a computer of our own'}, f)
        git('init', '-q', '-b', 'lists', cwd=work)
        git('config', 'user.name', name, cwd=work)
        git('config', 'user.email', email, cwd=work)
        git('config', 'core.autocrlf', 'false', cwd=work)
        git('add', '-A', cwd=work)
        git('commit', '-q', '-m', 'The games of the last week, as of %s UTC' % datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M'), cwd=work)
        if not push:
            say('Lists left in %s (--no-push).' % work)
            work = None
            return True
        git('push', '-q', '-f', git('remote', 'get-url', 'origin'), 'lists', cwd=work)
        say('The lists are kept on the branch "lists".')
        return True
    finally:
        if work:
            shutil.rmtree(work, ignore_errors=True)


def check(now):
    say('Now %s UTC. Last row of the count: %s. The morning count is %sdue.'
        % (now.strftime('%Y-%m-%d %H:%M'), last_row_day() or 'none', '' if count_due(now) else 'not '))
    try:
        name, email = who()
        say('Commits would be by %s <...@%s>.' % (name, email.split('@', 1)[1]))
    except RuntimeError as why:
        say(str(why))
    say('Python %s; git %s.' % (sys.version.split()[0], git('--version').replace('git version ', '')))
    say('Can reach GitHub: %s.' % ('yes' if subprocess.run(['git', 'ls-remote', '-q', 'origin', 'lists'], cwd=HERE,
                                                           capture_output=True).returncode == 0 else 'NO'))


def lock():
    """True if this run may go on: no other is running (a lock older than LOCK_STALE is from one that died)."""
    for _ in (1, 2):
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return True
        except FileExistsError:
            if time.time() - os.path.getmtime(LOCK) < LOCK_STALE:
                return False
            os.remove(LOCK)
    return False


def main():
    global log
    what = [a for a in sys.argv[1:] if not a.startswith('--')]
    what = what[0] if what else 'auto'
    push = '--no-push' not in sys.argv
    if what not in ('auto', 'count', 'games', 'check'):
        print(__doc__)
        return 2
    now = datetime.now(timezone.utc)
    if what == 'check':
        check(now)
        return 0
    os.makedirs(LOGS, exist_ok=True)
    log = open(os.path.join(LOGS, now.strftime('%Y-%m-%d') + '.txt'), 'a', encoding='utf-8')
    say('=== runner.py %s%s' % (what, '' if push else ' --no-push'))
    if not lock():
        say('Another run is still going: this one stops.')
        return 0
    try:
        up_to_date()
        ok = True
        if what == 'count' or (what == 'auto' and count_due(now)):
            ok = count(push) and ok
        if what in ('games', 'auto'):
            ok = games(push) and ok
        say('=== done' if ok else '=== done, with a part that did not work (see above)')
        return 0 if ok else 1
    except Exception as why:                                     # (said in the log; the next run tries again)
        say('=== stopped: %s' % why)
        return 1
    finally:
        os.remove(LOCK)
        log.close()


if __name__ == '__main__':
    sys.exit(main())
