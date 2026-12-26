"""Compute standings and per-game pick counts, then write data.enc (password-encrypted).

Run by the GitHub Action every 10 minutes. The output contains records and counts, plus who
picked each side of unfinished games on the current and next game days only. It never contains
names for later or finished games, who made which bonus pick, or tiebreaker guesses.

    PICKS_KEY=... SITE_PASSWORD=... python scripts/build.py
    python scripts/build.py --picks picks.json --espn espn.json --plain data.json   # local testing

Options:
  --picks FILE   read plaintext picks.json instead of decrypting picks.enc
  --espn FILE    read a saved ESPN scoreboard JSON instead of fetching it
  --plain FILE   also write the unencrypted payload (debugging; git-ignored as data.json)
"""
import argparse, json, os, sys, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import fbcrypto

ROOT = Path(__file__).resolve().parent.parent
ESPN = ("https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard"
        "?seasontype=3&groups=80&limit=200")
PLAYOFF = ("QF", "SF", "NC")
NAME_DAYS = 2  # the page shows names for the current game day; one extra day covers late Action runs
CT = timezone(timedelta(hours=-6))  # the whole season is in standard time


def fetch_espn():
    try:
        import truststore  # optional: use the OS certificate store when available
        truststore.inject_into_ssl()
    except ImportError:
        pass
    req = urllib.request.Request(ESPN, headers={"User-Agent": "family-bowl-scoreboard"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def espn_index(doc):
    out = {}
    for e in doc.get("events", []):
        c = e["competitions"][0]
        side = {x["homeAway"]: x for x in c["competitors"]}
        out[e["id"]] = dict(
            state=e["status"]["type"]["state"], date=e["date"],
            comp=[side["away"], side["home"]],
            tv="/".join(n for b in c.get("broadcasts", []) for n in b.get("names", [])),
        )
    return out


def team_label(t, known):
    """Our name for an ESPN team: the name used in games.json if we know its id, else ESPN's location."""
    return known.get(t["id"], t.get("location") or t.get("shortDisplayName"))


def resolve(games, espn, overrides):
    by_id = {g["id"]: g for g in games}
    known = {}
    for g in games:
        for name, tid in zip(g.get("teams", []), g.get("espnTeams", [])):
            known[tid] = name

    for g in games:  # games.json is in bracket order, so feeders are resolved first
        e = espn.get(g["id"])
        g["state"], g["w"], g["score"] = "pre", None, None
        if e:
            g["date"], g["tv"] = e["date"], e["tv"] or g.get("tv", "")
            real = [c for c in e["comp"] if int(c["team"]["id"]) > 0]
        if g["round"] in PLAYOFF:
            if e and len(real) == 2:
                g["teams"] = [team_label(c["team"], known) for c in e["comp"]]
            elif g["round"] == "QF":
                g["teams"] = [winner(by_id[g["src"][0]]), g["seed"]]
            else:
                g["teams"] = [winner(by_id[s]) for s in g["src"]]
        if e and e["state"] in ("in", "post"):
            g["state"] = e["state"]
            if e["state"] == "post":
                g["score"] = [int(c.get("score") or 0) for c in e["comp"]]
                won = [i for i, c in enumerate(e["comp"]) if c.get("winner")]
                g["w"] = won[0] if won else (0 if g["score"][0] > g["score"][1] else 1)
        o = overrides.get(g["id"])
        if o:
            if "score" in o:
                g["score"] = o["score"]
            if "winner" in o:
                g["w"] = g["teams"].index(o["winner"])
                g["state"] = "post"
    return by_id


def winner(g):
    return g["teams"][g["w"]] if g.get("w") is not None and g.get("teams") else None


def game_day(g):
    return datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(CT).date()


def compute(games, picks):
    people = picks["people"]
    P, B = picks.get("picks", {}), picks.get("bonus", {})
    N = len(people)

    dead = set()
    for g in games:
        if g["round"] and g["w"] is not None:
            dead.add(g["teams"][1 - g["w"]])

    rows = []
    for p in people:
        n = p["name"]
        W = L = Bw = left = alive = 0
        hist = []
        for g in games:
            if g["w"] is None:
                left += 1
                if g["round"] in PLAYOFF and B.get(n, {}).get(g["id"]) not in dead and B.get(n, {}).get(g["id"]):
                    alive += 1
                continue
            mine = P.get(n, {}).get(g["id"])
            if mine is not None:
                hist.append((g["date"], g["id"], int(mine == winner(g))))
                if mine == winner(g):
                    W += 1
                else:
                    L += 1
            if g["round"] in PLAYOFF and B.get(n, {}).get(g["id"]) == winner(g):
                Bw += 1
        pts = W + Bw
        rows.append(dict(n=n, nick=p.get("nick", ""), W=W, L=L, B=Bw,
                         pct=round(pts / (W + L), 6) if W + L else 0, pts=pts, max=pts + left + alive,
                         last=[h[2] for h in sorted(hist)[-5:]]))  # oldest to newest, 1 = correct
    rows.sort(key=lambda r: (-r["pct"], -r["W"], r["n"]))
    for k, r in enumerate(rows):
        r["rk"] = rows[k - 1]["rk"] if k and r["pct"] == rows[k - 1]["pct"] else k + 1
    top = max(r["pts"] for r in rows) if rows else 0
    ties = {}
    for r in rows:
        ties[r["rk"]] = ties.get(r["rk"], 0) + 1
    for r in rows:
        r["tie"] = ties[r["rk"]] > 1
        r["out"] = r["max"] < top
        del r["pts"]

    # Same rule as the page: the current game day is the earliest one with an unfinished game.
    named = sorted({game_day(g) for g in games if g["w"] is None and all(g.get("teams") or [None])})[:NAME_DAYS]
    out_games = []
    for g in games:
        o = dict(id=g["id"], bowl=g["bowl"], round=g["round"], date=g["date"], tv=g.get("tv", ""),
                 teams=g.get("teams") or [None, None], state=g["state"])
        for k in ("ranks", "seedNo"):
            if k in g:
                o[k] = g[k]
        picked = [P[n][g["id"]] for n in P if g["id"] in P[n]]
        if g["w"] is not None:
            o["score"], o["w"] = g["score"], g["w"]
        if picked and all(o["teams"]):
            o["counts"] = [sum(1 for t in picked if t == o["teams"][k]) for k in (0, 1)]
            if g["w"] is None and game_day(g) in named:
                o["who"] = [sorted(n for n in P if P[n].get(g["id"]) == o["teams"][k]) for k in (0, 1)]
        out_games.append(o)

    def tally(gid, options=None):
        bp = [B[n][gid] for n in B if gid in B[n]]
        opts = list(dict.fromkeys((options or []) + bp))
        rows_ = [[t, sum(1 for x in bp if x == t), t in dead] for t in opts]
        return sorted(rows_, key=lambda r: -r[1])

    by_id = {g["id"]: g for g in games}
    bonus = {"qf": [], "sf": [], "nc": []}
    for g in games:
        if g["round"] == "QF":
            f = by_id[g["src"][0]]
            bonus["qf"].append(dict(bowl=g["bowl"].split(" · ")[0],
                                    label=f"({g['seedNo']}) {g['seed']} vs {' / '.join(f['teams'])}",
                                    rows=tally(g["id"], [g["seed"]] + f["teams"])))
        elif g["round"] == "SF":
            bonus["sf"].append(dict(bowl=g["bowl"].split(" · ")[0], rows=tally(g["id"])))
        elif g["round"] == "NC":
            bonus["nc"] = tally(g["id"])

    return dict(v=1, preview=bool(picks.get("preview")), N=N, standings=rows, games=out_games, bonus=bonus)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--picks")
    ap.add_argument("--espn")
    ap.add_argument("--plain")
    a = ap.parse_args()

    games = json.loads((ROOT / "games.json").read_text(encoding="utf-8"))["games"]
    ov_path = ROOT / "overrides.json"
    overrides = json.loads(ov_path.read_text(encoding="utf-8")) if ov_path.exists() else {}
    overrides = {k: v for k, v in overrides.items() if not k.startswith("_")}

    if a.picks:
        picks = json.loads(Path(a.picks).read_text(encoding="utf-8"))
    else:
        picks = fbcrypto.open_key(os.environ["PICKS_KEY"],
                                  json.loads((ROOT / "picks.enc").read_text()))

    espn_doc = json.loads(Path(a.espn).read_text(encoding="utf-8")) if a.espn else fetch_espn()
    resolve(games, espn_index(espn_doc), overrides)
    data = compute(games, picks)

    if a.plain:
        Path(a.plain).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")

    pw = os.environ.get("SITE_PASSWORD")
    if not pw:
        print("SITE_PASSWORD not set; data.enc not written")
        return
    enc_path = ROOT / "data.enc"
    salt = iters = None
    if enc_path.exists():
        old = json.loads(enc_path.read_text())
        salt, iters = fbcrypto.unb64(old["salt"]), old["iter"]
        key = fbcrypto.derive(pw, salt, iters)
        try:
            prev = fbcrypto.open_derived(key, old)
            prev.pop("updated", None)
            if prev == json.loads(json.dumps(data, ensure_ascii=False)):
                print("no change")
                return
        except Exception:
            print("password changed; re-encrypting with a new salt")
            salt = None
    if salt is None:
        salt, iters = os.urandom(16), fbcrypto.ITER
        key = fbcrypto.derive(pw, salt, iters)
    data["updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    enc_path.write_text(json.dumps(fbcrypto.seal_derived(key, salt, data, iters)) + "\n")
    print("data.enc written")


if __name__ == "__main__":
    main()
