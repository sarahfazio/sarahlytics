"""
scraper.py
----------
Pulls r/nba posts (and optionally comments) that mention NBA players, using
the Arctic Shift Reddit archive (https://arctic-shift.photon-reddit.com).

Why not Reddit directly?
  Since ~Oct 2026 Reddit answers anonymous .json requests (including
  /r/<sub>/search.json) with a 403 "blocked by network security" page, and
  official API access requires approval. Arctic Shift is a free third-party
  archive of Reddit posts/comments with its own JSON API — no key needed.
  API docs: https://github.com/ArthurHeitmann/arctic_shift/blob/master/api/README.md

How fetching works:
  - The time range is split into WINDOW_DAYS windows, and each window is paged
    through newest → oldest (100 posts per request).
  - If a window keeps failing, it is split in half and each half is retried,
    down to MIN_WINDOW_HOURS. Only a window that still fails at that size is
    recorded as a gap — gaps are printed at the end of the run.
  - Arctic Shift returns *every* matching post, not Reddit's "top" list, so
    there's no ~240-post pagination ceiling. Post counts are a real volume signal.
  - Posts removed by mods/Reddit or deleted are skipped (EXCLUDE_REMOVED) —
    Reddit's own search didn't show those either.
  - score / num_comments are refreshed by the archive ~36h after posting, so
    posts from the last day or two show 0–1 upvotes.

Rate limiting / throttling:
  Arctic Shift throttles with 429 *and* with 422 "Timeout. Maybe slow down a
  bit", both carrying an X-RateLimit-Reset header (seconds). We wait exactly
  that long (+1s) instead of backing off for minutes. 5xx / network errors use
  exponential backoff.

Per-player cache (resume):
  Each player's posts are saved to cache/ as soon as that player finishes.
  Re-running on the same day skips cached players, so a crash or Ctrl-C only
  loses the player in progress. Delete cache/ to force a fresh fetch.
"""

import collections
import glob
import json
import os
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone

import requests

HEADERS = {"User-Agent": "nba-sentiment-analysis/2.0 (personal research project)"}
BASE_URL = "https://arctic-shift.photon-reddit.com/api"
REDDIT_URL = "https://www.reddit.com"

# Seconds to wait between every HTTP request.
REQUEST_DELAY = 7

# Skip posts that were removed by moderators/Reddit or deleted by the author.
EXCLUDE_REMOVED = True

PAGE_SIZE = 100          # Arctic Shift max per request
WINDOW_DAYS = 30         # starting size of each date window
MIN_WINDOW_HOURS = 12    # stop splitting failing windows below this size

THROTTLE_RETRIES = 8     # 422/429 retries (short waits) before splitting a window
ERROR_RETRIES = 5        # 5xx / network-error retries (exponential backoff)

CACHE_DIR = "cache"

# Print one line per successful request (time, date window, items, latency)
LOG_REQUESTS = True

# How far back each TIME_FILTER reaches. "all" starts at r/nba's early days.
_TIME_FILTER_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}
_ALL_START = datetime(2008, 1, 1, tzinfo=timezone.utc)

# Gaps (unfetchable date ranges) per player from the most recent scrape
LAST_RUN_GAPS: dict[str, list[tuple[str, str]]] = {}


# ── HTTP ──────────────────────────────────────────────────────────────────────

def _get(endpoint: str, params: dict) -> list | None:
    """
    GET an Arctic Shift endpoint. Returns the "data" list, or None if the
    request still fails after all retries (caller decides what to do).
    """
    url = f"{BASE_URL}/{endpoint}"
    throttles = errors = 0

    while throttles < THROTTLE_RETRIES and errors < ERROR_RETRIES:
        try:
            resp = requests.get(url, headers=HEADERS, params=params, timeout=60)

            if resp.status_code in (422, 429):
                throttles += 1
                reset = int(resp.headers.get("X-RateLimit-Reset", 0) or 0)
                wait = min(max(reset + 1, 5), 120)
                print(f"    {datetime.now():%H:%M:%S} throttled ({resp.status_code}) — waiting {wait}s ({throttles}/{THROTTLE_RETRIES})")
                time.sleep(wait)
                continue

            if resp.status_code >= 500:
                raise requests.RequestException(f"server error {resp.status_code}")

            resp.raise_for_status()
            body = resp.json()
            if body.get("error"):
                raise requests.RequestException(body["error"])
            data = body.get("data") or []
            if LOG_REQUESTS:
                span = ""
                if "after" in params and "before" in params:
                    span = f" {_fmt(int(params['after']))} → {_fmt(int(params['before']))}"
                print(f"    {datetime.now():%H:%M:%S} GET {endpoint}{span} → "
                      f"{resp.status_code}, {len(data)} items, {resp.elapsed.total_seconds():.1f}s")
            return data

        except (requests.RequestException, ValueError) as e:
            errors += 1
            wait = 10 * (2 ** (errors - 1))  # 10s, 20s, 40s, 80s, 160s
            print(f"    error: {e} — retrying in {wait}s ({errors}/{ERROR_RETRIES})")
            time.sleep(wait)

    return None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _time_range(time_filter: str) -> tuple[int, int]:
    end = datetime.now(timezone.utc)
    if time_filter == "all":
        start = _ALL_START
    elif time_filter in _TIME_FILTER_DAYS:
        start = end - timedelta(days=_TIME_FILTER_DAYS[time_filter])
    else:
        raise ValueError(f"Unknown time_filter {time_filter!r}; use day/week/month/year/all")
    return int(start.timestamp()), int(end.timestamp())


def _windows(start: int, end: int) -> list[tuple[int, int]]:
    """Split [start, end] into WINDOW_DAYS windows, newest first."""
    step = WINDOW_DAYS * 86400
    out, cur = [], end
    while cur > start:
        out.append((max(start, cur - step), cur))
        cur -= step
    return out


def _fmt(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M")


def _is_removed(post: dict) -> bool:
    return bool(post.get("removed_by_category")) or post.get("selftext") in ("[removed]", "[deleted]")


def _cache_path(player: str, subreddit: str, time_filter: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", player.lower()).strip("-")
    day = datetime.now().strftime("%Y%m%d")
    return os.path.join(CACHE_DIR, f"{subreddit}_{slug}_{time_filter}_{day}.json")


def _to_record(post: dict, player: str, subreddit: str) -> dict:
    return {
        "player":       player,
        "source_type":  "post",
        "subreddit":    subreddit,
        "post_id":      post.get("id", ""),
        "title":        post.get("title", "") or "",
        "text":         f"{post.get('title', '')} {post.get('selftext', '') or ''}".strip(),
        "created_utc":  post.get("created_utc", 0),
        "url":          f"{REDDIT_URL}{post.get('permalink', '')}",
        "score":        post.get("score", 0),        # upvotes
        "num_comments": post.get("num_comments", 0), # comment count
    }


# ── Fetching ──────────────────────────────────────────────────────────────────

def _fetch_all_posts(player: str, subreddit: str, time_filter: str) -> tuple[list[dict], list, dict]:
    """
    Fetch every matching post in the time range, splitting failing windows.
    Returns (records, gaps, stats).
    """
    start, end = _time_range(time_filter)
    stack = _windows(start, end)[::-1]        # pop() takes the newest first
    posts: dict[str, dict] = {}
    gaps: list[tuple[int, int]] = []
    stats = {"requests": 0, "splits": 0, "removed": 0}

    while stack:
        lo, hi = stack.pop()
        before = hi

        while True:
            if stats["requests"]:
                time.sleep(REQUEST_DELAY)
            stats["requests"] += 1

            batch = _get("posts/search", {
                "subreddit": subreddit,
                "query":     player,
                "after":     lo,
                "before":    before,
                "sort":      "desc",
                "limit":     PAGE_SIZE,
            })

            if batch is None:
                # Couldn't fetch [lo, before] — split it, or record a gap if too small
                if before - lo > MIN_WINDOW_HOURS * 3600:
                    mid = lo + (before - lo) // 2
                    stack.append((lo, mid))
                    stack.append((mid, before))   # newer half next
                    stats["splits"] += 1
                    print(f"  splitting {_fmt(lo)} → {_fmt(before)} into two halves")
                else:
                    gaps.append((lo, before))
                    print(f"  GAP: could not fetch {_fmt(lo)} → {_fmt(before)}")
                break

            for post in batch:
                if EXCLUDE_REMOVED and _is_removed(post):
                    stats["removed"] += 1
                    continue
                pid = post.get("id", "")
                if pid and pid not in posts:
                    posts[pid] = _to_record(post, player, subreddit)

            if len(batch) < PAGE_SIZE:
                break
            oldest = min(int(p.get("created_utc", before)) for p in batch)
            if oldest <= lo or oldest >= before:
                break
            before = oldest   # page backwards within the window

    return list(posts.values()), gaps, stats


def search_subreddit(
    player_name: str,
    subreddit: str = "nba",
    limit: int | None = None,
    time_filter: str = "year",
    sort: str = "top",
    fetch_comments: bool = False,
) -> list[dict]:
    """
    Collect posts in a subreddit whose title/selftext mention a player name.

    Args:
        player_name:     e.g. "LeBron James" (matches posts containing both words)
        subreddit:       default "nba"; also accepts team subs like "lakers"
        limit:           None = keep every matching post in the time range.
                         An integer keeps only that many, chosen by `sort`.
        time_filter:     "day", "week", "month", "year", "all"
        sort:            which posts to keep when `limit` is set:
                         "top" = highest upvotes, "new" = most recent
        fetch_comments:  if True, also fetch top-level comments for each kept post
                         (adds 1 request per post — slow)

    Returns:
        list of dicts with keys:
            player, source_type, subreddit, post_id, text, created_utc, url,
            score, num_comments
    """
    if sort not in ("top", "new"):
        raise ValueError(f"Unsupported sort {sort!r} with Arctic Shift; use 'top' or 'new'")

    limit_label = "all" if limit is None else str(limit)
    mode = "posts + comments" if fetch_comments else "posts only"
    print(f"Searching r/{subreddit} for '{player_name}' (keep={sort}, {time_filter}, limit={limit_label}, {mode})...")

    cache = _cache_path(player_name, subreddit, time_filter)
    if os.path.exists(cache):
        with open(cache) as f:
            saved = json.load(f)
        records, gaps = saved["records"], [tuple(g) for g in saved["gaps"]]
        print(f"  Loaded {len(records)} posts from {cache} (cached earlier today)")
    else:
        t0 = time.time()
        records, gaps, stats = _fetch_all_posts(player_name, subreddit, time_filter)
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(cache, "w") as f:
            json.dump({"records": records, "gaps": gaps}, f)
        mins = (time.time() - t0) / 60
        print(f"  Fetched {len(records)} posts in {mins:.1f} min "
              f"({stats['requests']} requests, {stats['splits']} splits, "
              f"skipped {stats['removed']} removed/deleted) → cached to {cache}")

    LAST_RUN_GAPS[player_name] = [(_fmt(a), _fmt(b)) for a, b in gaps]

    # Apply a fixed limit after collecting, using `sort` to choose which to keep
    if limit is not None:
        key = "score" if sort == "top" else "created_utc"
        records = sorted(records, key=lambda r: r[key], reverse=True)[:limit]

    if fetch_comments:
        comments = []
        for rec in records:
            comments.extend(_fetch_comments(rec["post_id"], player_name, subreddit, rec["url"]))
        records = records + comments

    print(f"  Using {len(records)} records for '{player_name}'"
          + (f" — {len(gaps)} gap(s)" if gaps else ""))
    return records


def _fold(text: str) -> str:
    """Lowercase and strip accents, so 'Jokić' matches 'Jokic'."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def _name_matcher(player: str):
    """True if every word of the player's name appears as a whole word."""
    pats = [re.compile(rf"\b{re.escape(tok)}\b") for tok in _fold(player).split()]
    return lambda folded_text: all(p.search(folded_text) for p in pats)


GAME_THREAD_FLAIRS = ("Game Thread", "Post Game Thread")


def _name_key(name: str) -> str:
    """Folded name without suffixes/periods: 'P.J. Washington Jr.' -> 'pj washington'."""
    k = _fold(name).replace(".", "")
    k = re.sub(r"\s+(jr|sr|ii|iii|iv)$", "", k.strip())
    return re.sub(r"\s+", " ", k)


def _phrase(words: str) -> re.Pattern:
    """Whole-phrase pattern; hyphens and spaces inside names are interchangeable."""
    parts = [re.escape(w) for w in re.split(r"[\s-]+", words) if w]
    return re.compile(r"\b" + r"[\s-]+".join(parts) + r"\b")


def load_roster(path: str) -> list[str]:
    """Read one player name per line (lines starting with # are comments)."""
    with open(path, encoding="utf-8") as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]


def _fold_keep(text: str) -> str:
    """Strip accents but keep case: 'Jokić' -> 'Jokic'."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def _phrase_cs(words: str) -> re.Pattern:
    """Case-sensitive whole-phrase pattern (for nicknames / last names)."""
    parts = [re.escape(w) for w in re.split(r"[\s-]+", words.replace(".", "")) if w]
    return re.compile(r"(?<![A-Za-z])" + r"[\s-]+".join(parts) + r"(?![A-Za-z])")


def _prep(text: str) -> str:
    return _fold(text).replace(".", "")


# Player last names that are ordinary English words ("Green", "Love"), saved
# from the Mac's /usr/share/dict/words. Linux (where the daily job runs) has a
# different word list or none, which would change who gets credited for posts,
# so this file is used when it exists. Rebuild it after changing the roster:
#   python -c "import scraper; scraper.save_surname_words('players_2026-27.txt')"
SURNAME_WORDS_FILE = "surname_words.txt"
DICT_FILE = "/usr/share/dict/words"


def _english_words() -> set[str]:
    if os.path.exists(SURNAME_WORDS_FILE):
        with open(SURNAME_WORDS_FILE, encoding="utf-8") as f:
            return {w.strip() for w in f if w.strip()}
    try:
        with open(DICT_FILE) as wf:
            return {w.strip().lower() for w in wf}
    except OSError:
        return set()


def save_surname_words(roster_file: str, extra: list[str] = ()) -> int:
    """Write SURNAME_WORDS_FILE from DICT_FILE (run on a Mac)."""
    with open(DICT_FILE) as wf:
        english = {w.strip().lower() for w in wf}
    names = load_roster(roster_file) + list(extra)
    lasts = {_name_key(n).split()[-1] for n in names if len(_name_key(n).split()) >= 2}
    words = sorted(l for l in lasts if l in english)
    with open(SURNAME_WORDS_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(words) + "\n")
    return len(words)


def auto_aliases(roster: list[str]) -> dict[str, list[str]]:
    """
    Last-name nicknames for every roster player whose last name is unique in
    the roster, longer than 3 letters, and not an ordinary English word
    (/usr/share/dict/words) — e.g. "Wembanyama", but not "Green" or "Love".
    Used when analysing every player, so titles like "Wembanyama blocks..."
    are credited without the full name.
    """
    english = _english_words()
    keys = {n: _name_key(n) for n in roster}
    counts = collections.Counter(k.split()[-1] for k in keys.values() if len(k.split()) >= 2)
    out = {}
    for n, k in keys.items():
        parts = k.split()
        if len(parts) < 2:
            continue
        last = parts[-1]
        if counts[last] == 1 and len(last) > 3 and last not in english:
            words = [w for w in n.split() if not re.fullmatch(r"(Jr\.?|Sr\.?|II|III|IV)", w)]
            out[n] = [words[-1]]
    return out


def _lines(path: str):
    """Lines of a download-tool file, or of every monthly file in a folder (posts_store.py)."""
    paths = sorted(glob.glob(os.path.join(path, "*.jsonl"))) if os.path.isdir(path) else [path]
    for one in paths:
        with open(one, encoding="utf-8") as f:
            yield from f


def load_players_from_file(
    path: str,
    players: list[str],
    limit: int | None = None,
    time_filter: str = "all",
    sort: str = "top",
    attribution: str = "primary",
    roster: list[str] | None = None,
    exclude_game_threads: bool = True,
    aliases: dict[str, list[str]] | None = None,
) -> list[dict]:
    """
    Build records from a posts file downloaded with Arctic Shift's download
    tool (https://arctic-shift.photon-reddit.com/download-tool) — one JSON post
    per line — instead of calling the API.

    attribution:
      "primary" (default) — a post counts for a player only if it is genuinely
          ABOUT them: they are named in the title (full name or one of their
          `aliases`, e.g. "Steph", "SGA") and are the first player named there.
          Other players are recognised from `roster` by full name, or by last
          name when it is unique in the roster and not an ordinary English
          word (checked against /usr/share/dict/words). Aliases and last names
          must be capitalised ("Ant", not "ant"). The text scored for them is the
          title plus only the body sentences that mention them (full name, or
          last name if no other roster player shares it) — so sentiment about
          other players or topics in the same post isn't credited to them.
      "any" — old behaviour: every word of the name appears anywhere in the
          title or body, and the whole post is scored.

    Each record keeps the full post in `full_text`; `text` is what gets scored.
    Game Thread / Post Game Thread posts (auto-generated box scores that name
    every rostered player) are skipped when exclude_game_threads is True.
    time_filter "all" keeps the whole file. Removed/deleted posts are skipped
    when EXCLUDE_REMOVED is True.
    """
    if sort not in ("top", "new"):
        raise ValueError(f"Unsupported sort {sort!r}; use 'top' or 'new'")
    if attribution not in ("primary", "any"):
        raise ValueError(f"Unsupported attribution {attribution!r}; use 'primary' or 'any'")
    start = None if time_filter == "all" else _time_range(time_filter)[0]

    if attribution == "primary":
        # One entry per person: roster spellings ("Jokić") and config spellings
        # ("Jokic") fold to the same key; the config spelling wins.
        by_key = {_name_key(n): n for n in (roster or [])}
        by_key.update({_name_key(p): p for p in players})
        everyone = list(by_key.values())
        english = _english_words()
        last_counts = collections.Counter(_name_key(n).split()[-1] for n in everyone)

        # Per person: case-insensitive full-name pattern + case-sensitive extras
        name_pats: dict[str, tuple[list, list]] = {}
        for n in everyone:
            k = _name_key(n)
            if len(k.split()) < 2:
                continue
            full = [_phrase(k)]
            extra = []
            if n in players:
                for a in (aliases or {}).get(n, []):
                    extra.append(_phrase_cs(_fold_keep(a)))
            else:
                last = k.split()[-1]
                if last_counts[last] == 1 and len(last) > 3 and last not in english:
                    extra.append(_phrase_cs(_fold_keep(n.split()[-1] if not re.search(
                        r"(Jr\.?|Sr\.?|II|III|IV)$", n) else n.split()[-2])))
            name_pats[n] = (full, extra)

        def first_hit(name, raw, low):
            full, extra = name_pats[name]
            hits = [m.start() for pat in full for m in [pat.search(low)] if m]
            hits += [m.start() for pat in extra for m in [pat.search(raw)] if m]
            return min(hits) if hits else None
    else:
        matchers = {p: _name_matcher(p) for p in players}

    per_player: dict[str, list[dict]] = {p: [] for p in players}
    total = removed = too_old = bad = threads = not_primary = 0

    print(f"Loading posts from {path} (time_filter={time_filter}, attribution={attribution})...")
    for line in _lines(path):
        try:
            post = json.loads(line)
        except ValueError:
            bad += 1
            continue
        total += 1
        if EXCLUDE_REMOVED and _is_removed(post):
            removed += 1
            continue
        if start is not None and int(post.get("created_utc", 0)) < start:
            too_old += 1
            continue
        if exclude_game_threads and (post.get("link_flair_text") or "") in GAME_THREAD_FLAIRS:
            threads += 1
            continue

        title = post.get("title", "") or ""
        body = post.get("selftext", "") or ""
        full_text = f"{title} {body}".strip()

        if attribution == "any":
            folded = _fold(full_text)
            for player, match in matchers.items():
                if match(folded):
                    rec = _to_record(post, player, post.get("subreddit", "nba"))
                    rec["full_text"] = full_text
                    per_player[player].append(rec)
            continue

        # primary: who is the first player named in the title?
        raw_t, low_t = _fold_keep(title).replace(".", ""), _prep(title)
        first, first_pos, named_target = None, len(raw_t) + 1, False
        for name in name_pats:
            pos = first_hit(name, raw_t, low_t)
            if pos is None:
                continue
            if name in per_player:
                named_target = True
            if pos < first_pos:
                first, first_pos = name, pos
        if first not in per_player:
            if named_target:
                not_primary += 1
            continue

        sentences = [x for x in re.split(r"(?<=[.!?])\s+|\n+", body) if x.strip()]
        mine = [x for x in sentences
                if first_hit(first, _fold_keep(x).replace(".", ""), _prep(x)) is not None]
        rec = _to_record(post, first, post.get("subreddit", "nba"))
        rec["text"] = " ".join([title] + mine).strip()
        rec["full_text"] = full_text
        per_player[first].append(rec)

    print(f"  {total} posts in file, skipped {removed} removed/deleted"
          + (f", {threads} game threads" if threads else "")
          + (f", {too_old} outside time range" if too_old else "")
          + (f", {bad} unreadable lines" if bad else ""))
    if attribution == "primary":
        print(f"  {not_primary} posts named one of these players in the title "
              f"but were primarily about someone else — not credited")

    all_records = []
    for player, records in per_player.items():
        if limit is not None:
            key = "score" if sort == "top" else "created_utc"
            records = sorted(records, key=lambda r: r[key], reverse=True)[:limit]
        print(f"  {player}: {len(records)} posts")
        all_records.extend(records)

    print(f"\nTotal records collected: {len(all_records)}")
    return all_records


def _fetch_comments(
    post_id: str,
    player_name: str,
    subreddit: str,
    url: str,
) -> list[dict]:
    """
    Fetch top-level comments for a single post.
    Each call costs 1 HTTP request + REQUEST_DELAY seconds.
    """
    time.sleep(REQUEST_DELAY)
    data = _get("comments/search", {"link_id": post_id, "limit": PAGE_SIZE})

    if not data:
        return []

    comments = []
    for c in data:
        if c.get("parent_id") != f"t3_{post_id}":   # top-level only
            continue
        body = c.get("body", "")
        if body in ("[deleted]", "[removed]", ""):
            continue
        comments.append({
            "player":       player_name,
            "source_type":  "comment",
            "subreddit":    subreddit,
            "post_id":      post_id,
            "text":         body,
            "created_utc":  c.get("created_utc", 0),
            "url":          url,
            "score":        0,   # not meaningful for comments in this context
            "num_comments": 0,
        })

    return comments


def scrape_players(
    players: list[str],
    subreddits: list[str] = None,
    limit: int | None = None,
    time_filter: str = "year",
    sort: str = "top",
    fetch_comments: bool = False,
) -> list[dict]:
    """
    Scrape multiple players across multiple subreddits.

    Args:
        players:         list of player name strings
        subreddits:      subreddit names to search (default: ["nba"])
        limit:           max posts per player per subreddit, or None for all
        time_filter:     "day", "week", "month", "year", "all"
        sort:            "top" or "new" — which posts to keep when limit is set
        fetch_comments:  set True for comment data (much slower)

    Returns:
        combined list of all records across all players and subreddits
    """
    if subreddits is None:
        subreddits = ["nba"]

    LAST_RUN_GAPS.clear()
    all_records = []

    for player in players:
        for sub in subreddits:
            all_records.extend(search_subreddit(
                player_name=player,
                subreddit=sub,
                limit=limit,
                time_filter=time_filter,
                sort=sort,
                fetch_comments=fetch_comments,
            ))

    print(f"\nTotal records collected: {len(all_records)}")
    gappy = {p: g for p, g in LAST_RUN_GAPS.items() if g}
    if gappy:
        print("Date ranges that could not be fetched:")
        for p, g in gappy.items():
            print(f"  {p}: " + "; ".join(f"{a} → {b}" for a, b in g))
    else:
        print("No gaps — every date window was fetched.")
    return all_records
