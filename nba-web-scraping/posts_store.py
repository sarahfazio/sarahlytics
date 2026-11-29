"""
The r/nba posts the pipeline analyzes, kept as monthly .jsonl files
(data/posts/2026-11.jsonl, ...) so a scheduled job can add to them each day.

Only the fields the pipeline uses are stored; usernames and other author
fields are never saved. The files are still full Reddit posts, so they're
git-ignored rather than published in the (public) repo: the scheduled job
keeps them in GitHub's Actions cache, and if that's ever empty, update()
re-downloads everything from `start` (about 20 minutes).

update() asks Arctic Shift for every post since (newest stored post − N days):
new posts are added, and posts already stored are replaced with their latest
copy (upvotes, comment count, removed status). Note that Arctic Shift itself
reads each post twice — when it's posted and again ~36 hours later — so
upvotes stop changing after that, however far back the refresh reaches.
"""

import glob
import json
import os
import time
from datetime import datetime, timezone

from scraper import PAGE_SIZE, REQUEST_DELAY, _fmt, _get

# Fields kept from each post — nothing about who posted it
FIELDS = [
    "id", "created_utc", "title", "selftext", "permalink", "score",
    "num_comments", "link_flair_text", "removed_by_category", "subreddit",
]


def _slim(post: dict) -> dict:
    return {k: post[k] for k in FIELDS if post.get(k) not in (None, "")}


def _month(ts: int) -> str:
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime("%Y-%m")


def files(posts_dir: str) -> list[str]:
    return sorted(glob.glob(os.path.join(posts_dir, "*.jsonl")))


def iter_posts(posts_dir: str):
    """Every stored post, oldest month first."""
    for path in files(posts_dir):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)


def _load(posts_dir: str) -> dict[str, dict]:
    return {p["id"]: p for p in iter_posts(posts_dir)}


def _write(posts_dir: str, posts: dict[str, dict], months: set[str]) -> None:
    """Rewrite the given months' files, posts in time order."""
    os.makedirs(posts_dir, exist_ok=True)
    by_month: dict[str, list[dict]] = {m: [] for m in months}
    for p in posts.values():
        m = _month(p["created_utc"])
        if m in by_month:
            by_month[m].append(p)
    for m, items in by_month.items():
        items.sort(key=lambda p: (p["created_utc"], p["id"]))
        tmp = os.path.join(posts_dir, f".{m}.jsonl.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            for p in items:
                f.write(json.dumps(p, ensure_ascii=False, separators=(",", ":")) + "\n")
        os.replace(tmp, os.path.join(posts_dir, f"{m}.jsonl"))


def bootstrap(download_file: str, posts_dir: str) -> int:
    """One-time: build the store from a download-tool file (drops author fields)."""
    posts: dict[str, dict] = {}
    with open(download_file, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                p = _slim(json.loads(line))
                posts[p["id"]] = p
    _write(posts_dir, posts, {_month(p["created_utc"]) for p in posts.values()})
    return len(posts)


def update(posts_dir: str, refresh_days: int, start: str | None = None, subreddit: str = "nba") -> dict:
    """
    Fetch posts from (newest stored − refresh_days) to now, add new ones and
    refresh stored ones. Returns counts. Raises if a page can't be fetched, so
    a scheduled run fails loudly instead of publishing a partial update.
    """
    posts = _load(posts_dir)
    if posts:
        newest = max(p["created_utc"] for p in posts.values())
        after = int(newest) - refresh_days * 86400
    elif start:
        after = int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp())
        print(f"No posts stored in {posts_dir}/ yet — downloading everything since {start}.")
    else:
        raise RuntimeError(f"No posts in {posts_dir}/ and no start date to download from.")
    before = int(time.time())
    print(f"Updating posts: r/{subreddit} {_fmt(after)} → {_fmt(before)} "
          f"(new posts, plus the last {refresh_days} days refreshed)")

    seen: dict[str, dict] = {}
    cursor, requests_made = after, 0
    while True:
        if requests_made:
            time.sleep(REQUEST_DELAY)
        requests_made += 1
        batch = _get("posts/search", {
            "subreddit": subreddit,
            "after": cursor,
            "before": before,
            "sort": "asc",
            "limit": PAGE_SIZE,
            # No "fields" filter: the API rejects some of ours (permalink), so
            # whole posts come back and _slim() drops everything else
        })
        if batch is None:
            raise RuntimeError(f"Arctic Shift kept failing for {_fmt(cursor)} → {_fmt(before)}; nothing was saved.")
        fresh = [p for p in batch if p.get("id") and p["id"] not in seen]
        for p in batch:
            if p.get("id"):
                seen[p["id"]] = _slim(p)
        if len(batch) < PAGE_SIZE or not fresh:
            break
        # Next page starts at the last timestamp (one second back, so posts
        # sharing that second aren't skipped; duplicates are dropped above)
        cursor = max(int(p["created_utc"]) for p in batch) - 1

    added = sum(1 for k in seen if k not in posts)
    changed = sum(1 for k, p in seen.items() if k in posts and posts[k] != p)
    posts.update(seen)
    months = {_month(p["created_utc"]) for p in seen.values()}
    if added or changed:
        _write(posts_dir, posts, months)
    print(f"  {requests_made} requests, {len(seen)} posts fetched: {added} new, {changed} updated "
          f"(upvotes, comments or removed status); {len(posts)} stored in all")
    return {"fetched": len(seen), "added": added, "changed": changed, "total": len(posts)}


if __name__ == "__main__":
    import sys

    # python posts_store.py bootstrap r_nba_posts.jsonl   — one-time import
    # python posts_store.py update [days]                 — fetch new posts
    if len(sys.argv) >= 3 and sys.argv[1] == "bootstrap":
        n = bootstrap(sys.argv[2], "data/posts")
        print(f"Stored {n} posts in data/posts/")
    elif len(sys.argv) >= 2 and sys.argv[1] == "update":
        update("data/posts", int(sys.argv[2]) if len(sys.argv) > 2 else 14, start="2026-08-30")
    else:
        print(__doc__)
