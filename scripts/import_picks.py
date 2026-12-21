"""Convert the organizer's form export (CSV) into picks.json. Then run seal_picks.py.

    python scripts/import_picks.py "export.csv"

Expects one row per person and one column per game. Bowls and first-round games become regular
picks; quarterfinal, semifinal and title-game columns become bonus picks. Stops on anything it
cannot match. people.json (git-ignored) maps the name typed on the form to the name on the page:
    {"<name on form>": {"name": "Cale", "nick": "The Chairman"}, ...}
"""
import csv, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALIASES = {"Connecticut": "UConn", "Appalachian State": "App State", "Pittsburgh": "Pitt",
           "Miami (Ohio)": "Miami (OH)"}
norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())


def read_rows(path):
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    return [r for r in csv.reader(text.splitlines()) if any(c.strip() for c in r)]


def main():
    rows = read_rows(sys.argv[1])
    header, rows = rows[0], rows[1:]
    games = json.loads((ROOT / "games.json").read_text(encoding="utf-8"))["games"]
    people = json.loads((ROOT / "people.json").read_text(encoding="utf-8"))
    by_id = {g["id"]: g for g in games}

    def options(g):
        if "teams" in g:
            return set(g["teams"])
        return set().union(*(options(by_id[s]) for s in g["src"])) | ({g["seed"]} if "seed" in g else set())

    names = {t: t for g in games for t in options(g)} | ALIASES

    def team(text):
        """Longest known school name that starts the answer, ignoring a '#12 ' rank."""
        t = norm(re.sub(r"^#\d+\s+", "", text.strip()))
        hits = [k for k in names if t.startswith(norm(k))]
        return names[max(hits, key=lambda k: len(norm(k)))] if hits else None

    errs, cols = [], {}
    for i, h in enumerate(header):
        if not re.match(r"(Dec|Jan) \d+ - ", h):
            continue
        if "first round" in h.lower():
            picked = {team(r[i]) for r in rows if r[i].strip()}
            hit = [g for g in games if g["round"] == "R1" and picked <= options(g)]
        else:
            label = re.sub(r"\s*\([^)]*\)\s*$", "", h).split(" - ")[-1].replace("CFP ", "")
            hit = [g for g in games if g["bowl"].split(" · ")[0] == label]
        if len(hit) == 1 and hit[0]["id"] not in cols.values():
            cols[i] = hit[0]["id"]
        else:
            errs.append(f"column not matched to one game: {h}")
    errs += [f"no column for {g['bowl']}" for g in games if g["id"] not in cols.values()]

    name_col = next(i for i, h in enumerate(header) if "name" in h.lower() and h.lower() != "username")
    out = {"preview": False, "people": [], "picks": {}, "bonus": {}}
    for r in rows:
        p = people.get(r[name_col].strip())
        if not p:
            errs.append(f"not in people.json: {r[name_col]}")
            continue
        n = p["name"]
        if n in out["picks"]:
            errs.append(f"{n}: more than one submission")
        out["people"].append({"name": n, "nick": p.get("nick", "")})
        out["picks"][n], out["bonus"][n] = {}, {}
        for i, gid in cols.items():
            g, t = by_id[gid], team(r[i])
            if t not in options(g):
                errs.append(f"{n}: '{r[i]}' is not an option for {g['bowl']}")
                continue
            out["bonus" if g["round"] in ("QF", "SF", "NC") else "picks"][n][gid] = t
    errs += [f"no submission from {p['name']}" for p in people.values() if p["name"] not in out["picks"]]

    if errs:
        sys.exit("\n".join("ERROR: " + e for e in errs))
    (ROOT / "picks.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"picks.json written: {len(rows)} people, {len(cols)} games each")


if __name__ == "__main__":
    main()
