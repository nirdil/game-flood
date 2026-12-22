# Singularity Watch: Games

Everyone can make a game now. This counts how many do, every day.

**The page: https://nirdil.github.io/game-flood/**

## What is here

| File | What it is |
|---|---|
| `index.html` | The page. One file, no libraries; it reads the two CSV files and the lists of games, and draws everything itself. The only outside script is GoatCounter's, which counts visits without cookies. |
| `favicon.svg`, `favicon-32.png`, `apple-touch-icon.png` | The page's icon: a few of its squares. |
| `count.py` | The daily count. Reads about fifteen public pages, a few seconds apart, and adds one row to `data/new-games.csv`. Python 3, no packages. |
| `data/new-games.csv` | One row per count: itch.io, Steam, Poki, CrazyGames, and the two phone stores. An empty cell means that page could not be read that day. |
| `data/steam-days.csv` | New games on Steam on each day since 2022. |
| `games.py` | Which games are new. Every half hour it reads the top of itch.io's newest list and of Steam's newest releases, and keeps each new game's name, address, maker and the address of its picture. Python 3, no packages. |
| the branch `lists` | What `games.py` keeps: one file per day, for a week. It holds a single commit that every run replaces, so the lists do not pile up in the history. |
| `data/seen-poki.txt`, `data/seen-crazy.txt` | The games Poki and CrazyGames listed at the last count, so the next count can tell which are new. |
| `make-share-image.py`, `share.png` | The picture that shows when the page's link is posted. Drawn again after each morning's count, from the data. |
| `backfill-steam.py` | Read Steam's history once, on 2026-12-07. Not part of the daily run. |
| `.github/workflows/count.yml` | Runs `count.py` or `games.py`, keeps what they found, and puts the page up again. It runs when it is asked to. |
| `trigger/` | A small Cloudflare Worker that asks for those runs on time: the count once a day, the lists every half hour. GitHub's own schedule did not start them. Its one secret, a token for this repository's Actions, is kept at Cloudflare and is in no file. |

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
- "One every N seconds" and the counter on the page are estimates worked out from the last daily count. They are not a live feed.
- The squares on the page are the games `games.py` saw arrive. A game's hour is the hour it was first seen. itch.io refuses many pages in a row, so a run reads at most twelve, six seconds apart; that is room for about 20,000 games a day. When a run fails or more games come than a run takes in, some are missed; the page then says how many of the day's games it shows.
- Nobody here has played or checked the games. A square's name, description and picture are the game's own; the picture is loaded from itch.io or Steam when someone points at the square. Games marked as adult are listed without picture and description.

## To look at it on your own computer

    python -m http.server

Then open http://127.0.0.1:8000 . To count once by hand: `python count.py`. To list the new games once: `python games.py` (it writes into `lists/`, which the page reads).

From the makers of [Oinkwell](https://www.crazygames.com/game/oinkwell).
