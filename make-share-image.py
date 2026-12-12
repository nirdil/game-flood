"""Draws share.png: the picture that shows when the page's link is posted somewhere (1200 x 630).

    python make-share-image.py

It reads the two files in data/, so the picture carries real numbers: the newest day's count, with its date,
and Steam's bars month by month. The morning count runs it (.github/workflows/count.yml), so the picture
follows the page; it can be run by hand too.
(Places that show link pictures keep their own copy for days, so a new picture takes a while to appear.)

It needs Edge or Chrome: the picture is a small page, drawn here, that the browser turns into a PNG without
opening a window. Nothing is loaded from the web. The fonts are this computer's: Segoe UI and Cascadia Mono
on Windows, Inter and Cascadia Code on GitHub's machines (the workflow installs them).
"""
import csv
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'share.png')
BROWSERS = [
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/usr/bin/google-chrome', '/usr/bin/chromium',
]
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

PAGE = '''<!doctype html><meta charset="utf-8">
<style>
  html, body { margin: 0; width: 1200px; height: 630px; overflow: hidden; }
  body { color: #e9eefb; font-family: "Segoe UI", Inter, system-ui, sans-serif; position: relative; background:
      radial-gradient(900px 420px at 30%% -120px, rgba(51, 140, 237, .30), transparent 70%%),
      linear-gradient(rgba(255, 255, 255, .03) 1px, transparent 1px) 0 0 / 100%% 42px,
      linear-gradient(90deg, rgba(255, 255, 255, .03) 1px, transparent 1px) 0 0 / 42px 100%%,
      #0a0e18; }
  .mono { font-family: "Cascadia Mono", "Cascadia Code", Consolas, monospace; }
  #top { position: absolute; left: 64px; top: 50px; }
  .eyebrow { font-size: 19px; font-weight: 600; letter-spacing: .22em; color: #93a0bd; text-transform: uppercase; }
  h1 { margin: 8px 0 0; font-size: 78px; line-height: 1.05; letter-spacing: -.02em; font-weight: 750; }
  h1 em { font-style: normal; color: #7db7f5; text-shadow: 0 0 30px rgba(51, 140, 237, .6); }
  .lede { font-size: 29px; margin-top: 14px; }
  #n { position: absolute; left: 60px; top: 300px; font-size: 190px; font-weight: 700; line-height: 1; letter-spacing: -.04em;
       text-shadow: 0 0 44px rgba(51, 140, 237, .55); }
  #what { position: absolute; left: 66px; top: 500px; font-size: 26px; color: #e9eefb; }
  #where { position: absolute; left: 66px; bottom: 34px; font-size: 21px; color: #93a0bd; }
  svg { position: absolute; right: 56px; bottom: 84px; }
  #bars { position: absolute; right: 56px; bottom: 36px; font-size: 21px; color: #93a0bd; white-space: nowrap; }
</style>
<div id="top">
  <div class="eyebrow mono">A daily count of new games</div>
  <h1>Singularity Watch: <em>Games</em></h1>
  <div class="lede">Everyone can make a game now. This page counts how many do.</div>
</div>
<div id="n" class="mono">%(count)s</div>
<div id="what">new games in one day &nbsp;·&nbsp; %(day)s</div>
<div id="where" class="mono">nirdil.github.io/game-flood</div>
%(bars)s
<div id="bars">New games on Steam each month, %(first)s to %(last)s</div>
'''


def read(name):
    with open(os.path.join(HERE, 'data', name), encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def main():
    browser = next((b for b in sys.argv[1:] + BROWSERS if os.path.exists(b)), None)
    if not browser:
        raise SystemExit('No Edge or Chrome found. Give the path to one: python make-share-image.py "C:\\...\\chrome.exe"')

    # the big number: itch.io's last day and Steam's last full day, from the newest count that has both (as on the page)
    row = next((r for r in reversed(read('new-games.csv')) if r.get('all_day') and r.get('steam_day')), None)
    if not row:
        raise SystemExit('data/new-games.csv has no count with both itch.io and Steam in it.')
    when = date.fromisoformat(row['date'])

    # Steam's bars: the months that are over
    months = {}
    days = read('steam-days.csv')
    for d in days:
        months[d['date'][:7]] = months.get(d['date'][:7], 0) + int(d['games'])
    newest = date.fromisoformat(days[-1]['date'])
    whole = sorted(m for m in months if m < newest.strftime('%Y-%m'))      # (the newest month is not over: leave it out)
    W, H, most = 520, 250, max(months[m] for m in whole)
    slot = W / len(whole)
    bars = ''.join('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="2" fill="#e76624"/>'
                   % (i * slot, H - months[m] / most * H, slot - 2, months[m] / most * H) for i, m in enumerate(whole))
    name = lambda m: '%s %s' % (MONTHS[int(m[5:]) - 1], m[:4])

    page = PAGE % {
        'count': format(int(row['all_day']) + int(row['steam_day']), ','),
        'day': '%d %s %d' % (when.day, MONTHS[when.month - 1], when.year),
        'bars': '<svg width="%d" height="%d">%s</svg>' % (W, H, bars),
        'first': name(whole[0]), 'last': name(whole[-1]),
    }
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        html = os.path.join(folder, 'share.html')
        with open(html, 'w', encoding='utf-8') as f:
            f.write(page)
        new = os.path.join(folder, 'share.png')                           # (the old picture stays until the new one is there)
        subprocess.run([browser, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1',
                        '--window-size=1200,630', '--user-data-dir=' + os.path.join(folder, 'profile')]
                       + (['--no-sandbox'] if sys.platform.startswith('linux') else [])      # (a page written here, on a machine used once)
                       + ['--screenshot=' + new, 'file:///' + html.replace('\\', '/')],
                       check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(40):                                               # (the browser may come back before the file is all there)
            if os.path.exists(new) and os.path.getsize(new) > 10000:
                break
            time.sleep(.5)
        else:
            raise SystemExit('The browser made no picture.')
        shutil.copyfile(new, OUT)
    print('Wrote %s (%s, %s)' % (OUT, page.split('id="n" class="mono">')[1].split('<')[0], when.isoformat()))


if __name__ == '__main__':
    main()
