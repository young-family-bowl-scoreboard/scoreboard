"""Validate picks.json and encrypt it to picks.enc (safe to commit).

    python scripts/seal_picks.py [picks.json]

The key comes from the PICKS_KEY environment variable, or the git-ignored file .picks-key.
If neither exists, a new key is written to .picks-key. Copy that value into the repo's
PICKS_KEY Actions secret (Settings > Secrets and variables > Actions).

picks.json format (never commit it):
{
  "preview": false,                       # true shows the "placeholder picks" note
  "people": [{"name": "Cale", "nick": "The Chairman"}, ...],
  "picks":  {"Cale": {"<espn id>": "Tulsa", ...}},   # straight-up picks (bowls, R1, later CFP rounds)
  "bonus":  {"Cale": {"<QF/SF/NC espn id>": "Utah", ...}},
  "tiebreaker": {"Cale": 51}              # optional, never published
}
"""
import json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import fbcrypto

ROOT = Path(__file__).resolve().parent.parent


def validate(picks, games):
    errs, warns = [], []
    by_id = {g["id"]: g for g in games}
    names = [p["name"] for p in picks["people"]]
    if len(set(names)) != len(names):
        errs.append("duplicate names in people")
    fixed = [g for g in games if g["round"] in ("", "R1")]
    for n in names:
        mine = picks.get("picks", {}).get(n, {})
        for gid, team in mine.items():
            g = by_id.get(gid)
            if not g:
                errs.append(f"{n}: unknown game id {gid}")
            elif g.get("teams") and team not in g["teams"]:
                errs.append(f"{n}: '{team}' is not in {g['bowl']} {g['teams']}")
        missing = [g["bowl"] + " " + "/".join(g["teams"]) for g in fixed if g["id"] not in mine]
        if missing:
            warns.append(f"{n}: missing {len(missing)} picks, e.g. {missing[0]}")
        for gid in picks.get("bonus", {}).get(n, {}):
            if gid not in by_id or by_id[gid]["round"] not in ("QF", "SF", "NC"):
                errs.append(f"{n}: bonus pick for non-playoff game {gid}")
    for k in ("picks", "bonus", "tiebreaker"):
        for n in picks.get(k, {}):
            if n not in names:
                errs.append(f"{k}: '{n}' is not in people")
    return errs, warns


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "picks.json"
    picks = json.loads(src.read_text(encoding="utf-8"))
    games = json.loads((ROOT / "games.json").read_text(encoding="utf-8"))["games"]
    errs, warns = validate(picks, games)
    for w in warns:
        print("warning:", w)
    if errs:
        for e in errs:
            print("ERROR:", e)
        sys.exit(1)

    key = os.environ.get("PICKS_KEY")
    kf = ROOT / ".picks-key"
    if not key and kf.exists():
        key = kf.read_text().strip()
    if not key:
        key = fbcrypto.new_key()
        kf.write_text(key + "\n")
        print(f"New key written to {kf}. Add it as the PICKS_KEY Actions secret.")
    (ROOT / "picks.enc").write_text(json.dumps(fbcrypto.seal_key(key, picks)) + "\n")
    print(f"picks.enc written for {len(picks['people'])} people")


if __name__ == "__main__":
    main()
