# Singularity Watch: Games

Everyone can make a game now. This counts how many do, every day.

**The page: https://nirdil.github.io/game-flood/**

## What is here

| File | What it is |
|---|---|
| `index.html` | The page. One file, no libraries; it reads the two CSV files and draws everything itself. |
| `count.py` | The daily count. Reads about fifteen public pages, a second apart, and adds one row to `data/new-games.csv`. Python 3, no packages. |
| `data/new-games.csv` | One row per count: itch.io, Steam, Poki, CrazyGames, and the two phone stores. An empty cell means that page could not be read that day. |
| `data/steam-days.csv` | New games on Steam on each day since 2022. |
| `data/seen-poki.txt`, `data/seen-crazy.txt` | The games Poki and CrazyGames listed at the last count, so the next count can tell which are new. |
| `make-share-image.py`, `share.png` | The picture that shows when the page's link is posted. Drawn by hand-run script, from the data. |
| `backfill-steam.py` | Read Steam's history once, on 2026-12-07. Not part of the daily run. |
| `.github/workflows/count.yml` | Runs `count.py` once a day, keeps the new row, and puts the page up again. |

## Where the numbers come from

- **[itch.io](https://itch.io/games/newest)**: the number of results its browse pages show ("from the last day", "last 7 days", "last 30 days"), for browser games, Windows games and all games.
- **[Steam](https://store.steampowered.com/search/?sort_by=Released_DESC&category1=998)**: its own search, newest first, with each game's release date.
- **[Poki](https://poki.com)** and **[CrazyGames](https://www.crazygames.com)**: the list of games in their sitemaps.
- **42matters** ([Google Play](https://42matters.com/google-play-statistics-and-trends), [App Store](https://42matters.com/ios-apple-app-store-statistics-and-trends)): apps published last week and last month. These are 42matters' statistics, and they count all apps, not only games.

## What the numbers do and do not say

- They count how many games arrive. They do not say why.
- "A game" is a listing: prototypes, jam entries and demos count like finished games, and a game published in two places is counted in both.
- itch.io's "last day" is the 24 hours before the count, and also takes in a few older games that have just announced a new version.
- Steam's list holds only the games that are on the store today, so older months read a little low.
- itch.io, Poki and CrazyGames keep no history that can be read. Their lines start on 7 December 2026.
- "One every N seconds", the counter and the replay on the page are estimates worked out from the last daily count. They are not a live feed.

## To look at it on your own computer

    python -m http.server

Then open http://127.0.0.1:8000 . To count once by hand: `python count.py`.

From the makers of [Oinkwell](https://mishmishgames.itch.io/oinkwell).
