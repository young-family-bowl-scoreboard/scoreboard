# Family Bowl 2026–27

**Live site:** https://young-family-bowl-scoreboard.github.io/scoreboard/ (family password required)

Leaderboard and game tracker for the Family Bowl, a straight-up college football bowl pick 'em.

**Status:** Live with everyone's real picks. Results, schedule, live scores and lines come from ESPN.

## How it works
The page shows who picked each team only for the current game day's live and upcoming games. Everything else shows records and pick counts only. `data.enc` also holds names for the next game day, so they're ready if the Action runs late.

| File | Committed? | What it is |
|---|---|---|
| `picks.json` | **No** (git-ignored) | Everyone's raw picks. Stays on your computer. |
| `picks.enc` | Yes | `picks.json` encrypted with a private key (`PICKS_KEY`). |
| `data.enc` | Yes, by the Action | Standings, per-game pick counts, bonus tallies, and names for the current and next game days, encrypted with the family password. |
| `games.json` | Yes | Game list with ESPN event IDs and the playoff bracket. |
| `overrides.json` | Optional | Manual corrections, e.g. `{"401874403": {"winner": "Tulsa", "score": [23, 29]}}`. |

Every 10 minutes, the **Update scores** GitHub Action decrypts `picks.enc`, pulls results from ESPN, and runs `scripts/build.py`. If anything changed, it commits a new `data.enc`. The page asks for the password, decrypts `data.enc` in the browser, and reads live scores straight from ESPN.

## Secrets (Settings → Secrets and variables → Actions)
- `SITE_PASSWORD`: the family password. To change it, update the secret and run the Action. Everyone will be asked for the new password.
- `PICKS_KEY`: the contents of the git-ignored `.picks-key` file that `seal_picks.py` creates.

## Updating picks
```
python scripts/import_picks.py "export.csv"  # form export -> picks.json (names mapped by git-ignored people.json)
python scripts/seal_picks.py                 # validates, then writes picks.enc
git add picks.enc && git commit -m "Update picks" && git push
```
Pushing `picks.enc` triggers the Action right away. The scripts need `pip install cryptography`.

## Hosting
Served free with GitHub Pages from the `main` branch.
