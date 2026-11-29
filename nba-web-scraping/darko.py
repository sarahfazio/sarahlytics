"""
darko.py
--------
Pulls DARKO DPM (Daily Plus-Minus, https://www.darko.app) — a daily-updated
estimate of each player's impact in points per 100 possessions vs. an average
player. Free and public; the site's pages are built from SvelteKit
`__data.json` files, which this module reads and decodes.

  fetch_leaderboard()  -> current DPM for every player DARKO tracks (~500)
  fetch_history(id)    -> one player's DPM after every team game
  update_darko(names)  -> writes stats/darko_leaderboard.csv (everyone) and
                          stats/darko_dpm_history.csv (the named players)

Requests are spaced by REQUEST_DELAY seconds to be polite to the site.
"""

import time
import unicodedata

import pandas as pd
import requests

BASE = "https://www.darko.app"
HEADERS = {"User-Agent": "nba-sentiment-analysis/2.0 (personal research project)"}
REQUEST_DELAY = 1.5


def _fold(s: str) -> str:
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower().strip()


def _hydrate(arr: list):
    """Decode SvelteKit's devalue format: a flat list where values point at indices."""
    memo: dict[int, object] = {}

    def h(i):
        if not isinstance(i, int) or i < 0:
            return None
        if i in memo:
            return memo[i]
        v = arr[i]
        if v is None or not isinstance(v, (list, dict)):
            memo[i] = v
            return v
        if isinstance(v, list):
            if v and v[0] == "Date":
                memo[i] = v[1]
                return v[1]
            out: list = []
            memo[i] = out
            out.extend(h(j) for j in v)
            return out
        out_d: dict = {}
        memo[i] = out_d
        for k, j in v.items():
            out_d[k] = h(j)
        return out_d

    return h(0)


def _get_node(path: str) -> dict:
    r = requests.get(f"{BASE}{path}/__data.json", headers=HEADERS, timeout=60)
    r.raise_for_status()
    nodes = r.json()["nodes"]
    node = next(n for n in nodes if n and n.get("data"))
    return _hydrate(node["data"])


def _columns(table: dict) -> pd.DataFrame:
    """DARKO ships tables column-wise as {"keys": [...], "values": [[...], ...]}."""
    return pd.DataFrame(dict(zip(table["keys"], table["values"])))


def fetch_leaderboard() -> pd.DataFrame:
    o = _get_node("")
    df = _columns(o["players"])
    df["as_of"] = o.get("ratingsThrough")
    keep = ["nba_id", "player_name", "team_name", "dpm", "o_dpm", "d_dpm",
            "x_minutes", "season_games", "as_of"]
    return df[[c for c in keep if c in df.columns]].rename(columns={"player_name": "player"})


def fetch_history(nba_id: int, since: str) -> pd.DataFrame:
    o = _get_node(f"/player/{int(nba_id)}")
    h = _columns(o["history"])
    h = h[(h["date"] >= since) & (~h["future_game"].astype(bool))].sort_values("date")
    h["games"] = (h["seconds_played"].fillna(0) > 0).cumsum()
    return h[["date", "games", "dpm", "o_dpm", "d_dpm", "team_name"]]


def update_darko(player_names: list[str], since: str, out_dir: str = "stats") -> tuple[str, str]:
    """
    Refresh stats/darko_leaderboard.csv (all players) and
    stats/darko_dpm_history.csv (DPM after each team game since `since`,
    for the given players). Names are matched accent-insensitively; players
    DARKO doesn't track are skipped. Returns the two file paths.
    """
    import os
    os.makedirs(out_dir, exist_ok=True)

    print("Fetching DARKO leaderboard...")
    lb = fetch_leaderboard()
    lb_path = os.path.join(out_dir, "darko_leaderboard.csv")
    lb.to_csv(lb_path, index=False)
    print(f"  {len(lb)} players, ratings through {lb['as_of'].iloc[0]} → {lb_path}")

    by_name = {_fold(n): (int(i), n) for i, n in zip(lb["nba_id"], lb["player"])}
    wanted = [(p, by_name[_fold(p)]) for p in player_names if _fold(p) in by_name]
    missing = [p for p in player_names if _fold(p) not in by_name]

    print(f"Fetching DPM history for {len(wanted)} players (~{len(wanted) * REQUEST_DELAY / 60:.0f} min)...")
    frames = []
    for k, (name, (nba_id, _)) in enumerate(wanted, 1):
        try:
            h = fetch_history(nba_id, since)
            h.insert(1, "player", name)
            frames.append(h)
        except Exception as e:  # keep going; one bad page shouldn't sink the run
            print(f"  {name}: failed ({e})")
        if k % 25 == 0:
            print(f"  {k}/{len(wanted)}")
        time.sleep(REQUEST_DELAY)

    hist = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(
        columns=["date", "player", "games", "dpm", "o_dpm", "d_dpm", "team_name"])
    hist["as_of"] = lb["as_of"].iloc[0]
    hist["source"] = "https://www.darko.app/"
    hist_path = os.path.join(out_dir, "darko_dpm_history.csv")
    hist.to_csv(hist_path, index=False)
    print(f"  {len(hist)} rows → {hist_path}"
          + (f" (not in DARKO: {', '.join(missing[:8])}{'…' if len(missing) > 8 else ''})" if missing else ""))
    return lb_path, hist_path
