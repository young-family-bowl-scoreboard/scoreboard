"""Write a placeholder picks.json (random picks, real members) until the form export arrives.
Matches the real records after the first three games. Delete once real picks are loaded.

    python scripts/placeholder_picks.py
"""
import json, random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
games = json.loads((ROOT / "games.json").read_text(encoding="utf-8"))["games"]
by_id = {g["id"]: g for g in games}
rng = random.Random(2026122)

# name, nickname, which of the first three games they missed (None = 3-0)
PEOPLE = [("Cale", "The Chairman", None), ("Corbin", "", None), ("Riley", "", None), ("Nick", "", None),
          ("Jonathan", "", None), ("Missy", "", None), ("Brendan", "", None), ("Mary Kathryn", "", None),
          ("Aimee", "", 0), ("Britton", "", 2), ("Marin", "", 0), ("Curt", "", 1), ("Hailey", "", 2)]
FIRST3_WINNERS = ["Tulsa", "North Texas", "Fresno State"]

fixed = [g for g in games if g["round"] in ("", "R1")]
qf = [g for g in games if g["round"] == "QF"]
sf = [g for g in games if g["round"] == "SF"]
nc = [g for g in games if g["round"] == "NC"][0]

out = {"preview": True, "people": [], "picks": {}, "bonus": {}, "tiebreaker": {}}
for name, nick, miss in PEOPLE:
    out["people"].append({"name": name, "nick": nick})
    pk = {}
    for i, g in enumerate(fixed):
        if i < 3:
            w = FIRST3_WINNERS[i]
            pk[g["id"]] = w if miss != i else next(t for t in g["teams"] if t != w)
        else:
            pk[g["id"]] = rng.choice(g["teams"])
    out["picks"][name] = pk
    bn = {}
    for g in qf:
        bn[g["id"]] = g["seed"] if rng.random() < .55 else rng.choice(by_id[g["src"][0]]["teams"])
    for g in sf:
        bn[g["id"]] = bn[rng.choice(g["src"])]
    bn[nc["id"]] = bn[rng.choice(nc["src"])]
    out["bonus"][name] = bn
    out["tiebreaker"][name] = rng.randint(38, 70)

(ROOT / "picks.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
print("wrote placeholder picks.json")
