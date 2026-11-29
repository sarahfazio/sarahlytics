"""
main.py
-------
Entry point. Edit the config block below, then run:

    python main.py

What it does:
  1. Pulls r/nba posts mentioning each player in PLAYERS from the
     Arctic Shift Reddit archive (Reddit itself now blocks anonymous access)
  2. Scores every post/comment with VADER
  3. Saves scored data to output/<limit>posts_<timefilter>_<timestamp>/nba_sentiment.csv
  4. Prints a summary table
  5. Generates five charts and an interactive app.html in that same run folder
"""

import os

from scraper import scrape_players, load_players_from_file, load_roster, auto_aliases, _name_key, LAST_RUN_GAPS
from sentiment import score_records, use_nba_lexicon, set_name_mask
from analyze import save_data, summary_table, plot_comparison, plot_over_time, plot_distribution, plot_dimensions, plot_weekly_mean, build_web_app, add_weights, wmean, export_site_data

# ── ✏️  CONFIGURE HERE ────────────────────────────────────────────────────────

# FEATURED PLAYERS — starred in the app and drawn in the PNG charts.
# With ANALYZE_ALL_PLAYERS (below) every player in ROSTER_FILE is analysed too.
PLAYERS = [
    "LeBron James",
    "Stephen Curry",
    "Nikola Jokic",
    "Jayson Tatum",
    "Luka Doncic",
    "Kevin Durant",
    "Giannis Antetokounmpo",
    "Anthony Edwards",
    "Shai Gilgeous-Alexander",
    "Jimmy Butler",
]

# Analyse every player in ROSTER_FILE, not just PLAYERS (data-file mode only).
# The app lists them all, ranked by sentiment.
ANALYZE_ALL_PLAYERS = True

# Players need at least this many posts to count toward the all-player
# average/SD that z-scores are measured against. Also the app's default filter.
MIN_POSTS = 10

SUBREDDITS = ["nba"]   # add team subs like "lakers", "warriors" etc.
TIME_FILTER = "all"    # "day", "week", "month", "year", "all"
SORT = "top"           # which posts to keep when POST_LIMIT is set:
                       # "top" (most upvoted) or "new" (most recent)

# POST LIMIT
# Set to None to keep every matching post in the time range (no ~240 cap any
# more — the archive returns everything). This makes mention volume a genuine
# signal. Set to an integer (e.g. 100) to keep only the top/newest N per player.
# Note: the full range is still fetched either way; the limit is applied after.
POST_LIMIT = None

# Set to True to also scrape comments on each post.
# Warning: adds 1 HTTP request per post. With POST_LIMIT=None this can mean
# thousands of requests and many hours. Leave False unless you have time.
FETCH_COMMENTS = False

# SEASON START
# Opening night of the regular season, marked on the weekly-mean chart.
# 2026-27 season opened Tue Oct 20, 2026. Set to None to hide the line.
SEASON_START = "2026-10-20"

# ON-COURT STATS
# Player-impact ratings by date, drawn on each player's sentiment chart.
# Each history CSV needs: date, player, games, <column>. Lines are shown in
# standard deviations above the all-player average (league_file = the full
# league table those averages come from), never on a second y-axis.
# The app lets you pick between them; the PNG chart uses the first one.
STATS = [
    {   # DARKO Daily Plus-Minus: points per 100 possessions above average,
        # updated after every game (darko.app). A talent estimate that also
        # uses past seasons, so it moves slowly.
        "file": "stats/darko_dpm_history.csv", "column": "dpm",
        "league_file": "stats/darko_leaderboard.csv",
        "label": "DARKO DPM", "source": "darko.app",
    },
    # BPM history exists only for the featured 10 (stats/bpm_2026-27.csv):
    # {"file": "stats/bpm_2026-27.csv", "column": "bpm", "label": "BPM",
    #  "source": "Basketball-Reference"},
]

# Re-download DARKO before each run: the full leaderboard plus game-by-game
# history for every player with MIN_POSTS+ posts (~1.5 s per player).
REFRESH_DARKO = True

# DATA FILE
# Where the r/nba posts come from: a folder of monthly .jsonl files kept by
# posts_store.py (data/posts/), or a single .jsonl from Arctic Shift's download
# tool (https://arctic-shift.photon-reddit.com/download-tool). Players are
# matched locally; TIME_FILTER "all" uses everything. SUBREDDITS and
# FETCH_COMMENTS are ignored in this mode. Set to None to search the API per
# player instead.
DATA_FILE = "data/posts"

# DAILY UPDATE (DATA_FILE folder only)
# Before analysing, fetch every r/nba post since the newest one stored, and
# re-fetch the last REFRESH_DAYS days to pick up new upvote counts. Arctic
# Shift re-reads each post once, ~36 hours after it's posted, so upvotes only
# change that long — the extra days are a safety margin. If the folder is
# empty, everything since DATA_START is downloaded (~20 minutes).
UPDATE_POSTS = True
REFRESH_DAYS = 14
DATA_START = "2026-08-30"

# ATTRIBUTION (data-file mode only)
# "primary": a post counts for a player only if it's genuinely ABOUT them —
#   they're named in the title (full name or a PLAYER_ALIASES nickname) and
#   they're the first player named there (other players are recognised from
#   ROSTER_FILE). Only the title + body sentences that mention them are
#   scored, so sentiment about other players isn't credited to them.
# "any": old behaviour — any post containing the name, whole post scored.
ATTRIBUTION = "primary"
ROSTER_FILE = "players_2026-27.txt"   # one player name per line
EXCLUDE_GAME_THREADS = True           # skip box-score Game/Post Game Threads

# SENTIMENT SCORER
# "claude-haiku-5-5" — Claude judges how each post feels ABOUT the player
#   (handles defending a player, sarcasm, slang, facts vs. opinions). Needs an
#   Anthropic credential (`ant auth login` or ANTHROPIC_API_KEY) and costs about
#   $0.15 per 7,600 new posts; scores are saved in cache/, so re-runs only pay
#   for posts not scored before. "claude-opus-5-5" is slightly better, ~40x the cost.
# "vader" — free word-list scoring (the settings below tune it).
SENTIMENT_MODEL = "claude-haiku-5-5"

# With a Claude scorer: leave out posts that are pure news — facts with no
# sentiment toward the player (injury reports, transactions). True = leave out;
# False = keep them as 0, so neutral coverage pulls an average toward neutral.
EXCLUDE_NEUTRAL_NEWS = False

# Basketball word overrides for VADER (nba_lexicon.py): neutralises game
# actions like "steal"/"block", reads "nasty"/"clutch" as praise and
# "brick"/"washed" as criticism. False = plain VADER.
USE_NBA_LEXICON = True

# Injury reports ("ruled out", "torn ACL", "(right knee)"...) are facts, not
# opinions about a player. "exclude" leaves them out of the sentiment
# averages; "score" keeps them in.
INJURY_POSTS = "exclude"
INJURY_PATTERN = (r"injur|ruled out|will miss|\bout (?:for|indefinitely|tonight|with)|questionable|doubtful|"
                  r"surgery|\btorn\b|\btear\b|sprain|fractur|dislocat|\bMRI\b|day-to-day|strain|concussion|"
                  r"\((?:right|left) [a-z ]+\)")

# How posts are weighted when averaging a player's sentiment:
#   "sqrt"    — by √upvotes: a 10,000-upvote post counts 10x a 100-upvote post,
#               so widely seen posts matter much more without a few viral
#               posts deciding everything (default)
#   "log"     — by log(1 + upvotes): gentler — 10,000 vs 100 counts ~2x
#   "upvotes" — by raw upvotes: a few viral posts dominate
#   "none"    — every post counts equally
# The app has a switch to compare against the unweighted average.
WEIGHTING = "sqrt"

# Nicknames that count as naming the player (case-sensitive: "Ant", not "ant").
# Titles rarely use full names, so these matter a lot for post counts.
PLAYER_ALIASES = {
    "LeBron James":            ["LeBron", "Bron", "LBJ"],
    "Stephen Curry":           ["Steph Curry", "Steph", "Curry"],
    "Nikola Jokic":            ["Jokic", "Joker"],
    "Jayson Tatum":            ["Tatum"],
    "Luka Doncic":             ["Luka", "Doncic"],
    "Kevin Durant":            ["Durant", "KD"],
    "Giannis Antetokounmpo":   ["Giannis", "Antetokounmpo"],
    "Anthony Edwards":         ["Ant Edwards", "Ant-Man", "Ant"],
    "Shai Gilgeous-Alexander": ["SGA", "Shai", "Gilgeous-Alexander"],
    "Jimmy Butler":            ["Jimmy Buckets", "Butler"],
}

# SITE DATA
# Where to write the data file the sarahlytics site reads. Each run replaces
# it, so the site shows the latest numbers. None = don't write it.
SITE_DATA_PATH = "../public/data/nba-sentiment.json"

# ── RUN ───────────────────────────────────────────────────────────────────────


def describe_method() -> str:
    """The "How this is scored" text shown in the app, built from the config above."""
    first = STATS[0] if STATS else {}
    credit = ("Each post is credited to one player: the first player named in its title "
              "(full name or a nickname). " if DATA_FILE and ATTRIBUTION == "primary"
              else "Every post that mentions a player's name is credited to them. ")
    if SENTIMENT_MODEL != "vader":
        name = {"claude-haiku-5-5": "Claude Haiku 5.5", "claude-opus-5-5": "Claude Opus 5.5"}.get(SENTIMENT_MODEL, SENTIMENT_MODEL)
        method = (credit + f"{name} reads each post and scores how it feels about that player, from −1 to +1 — "
                  "so a post defending a player against critics counts as positive, sarcasm and r/nba slang are "
                  "read the way they're meant, and other players or topics in the post don't count.")
        if EXCLUDE_NEUTRAL_NEWS:
            method += " Pure news with no sentiment toward the player (injury reports, transactions) is left out."
        method += " Game threads and removed posts are left out."
    else:
        method = credit + ("Only the title and body sentences that mention that player are scored with VADER (−1 to +1). "
                           "Game threads and removed posts are left out.")
        method += " Player names are hidden from the scorer, since some are sentiment words (Smart, Holiday, Coward)."
        if INJURY_POSTS == "exclude":
            method += " Injury reports are left out: they're news, not opinions."
        if USE_NBA_LEXICON:
            method += (" VADER's word list is adjusted for basketball: game actions like steals and blocks "
                       "count as neutral, and words like “nasty” or “clutch” count as praise.")
    method += {"sqrt": " Each player's average weights posts by the square root of their upvotes: a post with 10,000 upvotes counts 10 times as much as one with 100.",
               "log": " Each player's average weights posts by log(1 + upvotes), so popular posts count more without letting one viral post decide it.",
               "upvotes": " Each player's average weights posts by their upvotes.",
               "none": ""}[WEIGHTING]
    if STATS:
        method += " On-court comparison: " + "; ".join(f"{x['label']} from {x['source']}" for x in STATS) + "."
        method += (f" Sentiment and {first.get('label', 'the stat')} are both shown in standard deviations above the "
                   f"average of the players with {MIN_POSTS}+ posts, so 0 means an average player on both. "
                   f"Buzz (each post's score × its weight, summed) measures how much and how warmly a player is "
                   "talked about. It's very lopsided — a few stars are far ahead — so for Gap it's ranked and the "
                   "rank spread onto the same bell-curve σ scale. "
                   f"Gap = {first.get('label', 'stat')} σ minus Buzz σ: above 0, a player plays better than he's "
                   "talked about; below 0, he's talked about more than his play earns.")
    return method


if __name__ == "__main__":
    # 0. Fetch new posts (and fresh upvote counts) into the posts folder
    if DATA_FILE and UPDATE_POSTS and not DATA_FILE.endswith(".jsonl"):
        from posts_store import update as update_posts
        update_posts(DATA_FILE, REFRESH_DAYS, start=DATA_START)

    # 1. Collect posts (from the posts folder or downloaded file, or the API)
    if DATA_FILE:
        roster = load_roster(ROSTER_FILE) if ROSTER_FILE else []
        targets, aliases = list(PLAYERS), dict(PLAYER_ALIASES)
        if ANALYZE_ALL_PLAYERS and roster:
            featured_keys = {_name_key(p) for p in PLAYERS}
            others = [n for n in roster if _name_key(n) not in featured_keys]
            targets += others
            auto = auto_aliases(roster)
            aliases.update({n: auto[n] for n in others if n in auto})
        raw_records = load_players_from_file(
            DATA_FILE,
            players=targets,
            limit=POST_LIMIT,
            time_filter=TIME_FILTER,
            sort=SORT,
            attribution=ATTRIBUTION,
            roster=roster or None,
            exclude_game_threads=EXCLUDE_GAME_THREADS,
            aliases=aliases,
        )
    else:
        raw_records = scrape_players(
            players=PLAYERS,
            subreddits=SUBREDDITS,
            limit=POST_LIMIT,
            time_filter=TIME_FILTER,
            sort=SORT,
            fetch_comments=FETCH_COMMENTS,
        )

    # 2. Score
    if SENTIMENT_MODEL != "vader":
        from llm_sentiment import score_records_llm
        df = score_records_llm(raw_records, model=SENTIMENT_MODEL)
        if not df.empty and EXCLUDE_NEUTRAL_NEWS:
            news = (~df["is_opinion"]) & (df["llm_stance"] == "neutral")
            print(f"Leaving out {int(news.sum())} news posts with no sentiment toward the player")
            df = df[~news].reset_index(drop=True)
    else:
        # VADER, with every player's name hidden from the scorer, since some
        # names are sentiment words to it ("Smart", "Holiday", "Coward")
        use_nba_lexicon(USE_NBA_LEXICON)
        if DATA_FILE:
            shorts = [a for names in aliases.values() for a in names]
            shorts += [a for names in auto_aliases(roster).values() for a in names]
            set_name_mask(list(roster) + list(PLAYERS), shorts)
        df = score_records(raw_records)
    if not df.empty and SENTIMENT_MODEL == "vader" and INJURY_POSTS == "exclude":
        inj = df["title"].fillna("").str.contains(INJURY_PATTERN, case=False, regex=True)
        print(f"Leaving out {int(inj.sum())} injury-report posts (INJURY_POSTS = 'exclude')")
        df = df[~inj].reset_index(drop=True)
    if not df.empty:
        df = add_weights(df, WEIGHTING)

    if df.empty:
        print("No data collected — the Arctic Shift archive may be down or rate-limiting. "
              "Check https://status.arctic-shift.photon-reddit.com and try again later.")
        exit(1)

    # 3. Save — creates a per-run folder, returns (tag, run_dir)
    # With a data file, label the folder by the data's real date span
    # (e.g. allposts_20260830-20261127_<timestamp>) since TIME_FILTER may be "all"
    if DATA_FILE:
        period = f"{df['created_at'].min():%Y%m%d}-{df['created_at'].max():%Y%m%d}"
    else:
        period = TIME_FILTER
    tag, run_dir = save_data(df, posts_per_player=POST_LIMIT, time_filter=period)

    # Record where the data came from / any date ranges the API couldn't return
    with open(os.path.join(run_dir, "gaps.txt"), "w") as f:
        if DATA_FILE:
            f.write(f"Loaded from {DATA_FILE} (Arctic Shift), "
                    f"posts dated {df['created_at'].min():%Y-%m-%d} to {df['created_at'].max():%Y-%m-%d} UTC.\n"
                    "Gaps can't be detected in this mode; check posts per day if in doubt.\n")
        else:
            gappy = {p: g for p, g in LAST_RUN_GAPS.items() if g}
            if not gappy:
                f.write("No gaps — every date window was fetched.\n")
            for p, g in gappy.items():
                f.write(f"{p}: " + "; ".join(f"{a} → {b} UTC" for a, b in g) + "\n")

    # 4. On-court stats: refresh DARKO for every player with enough posts
    counts = df["player"].value_counts()
    if REFRESH_DARKO and any("darko" in x.get("source", "") for x in STATS):
        from darko import update_darko
        names = sorted(set(counts[counts >= MIN_POSTS].index) | set(PLAYERS))
        update_darko(names, since=SEASON_START or "2026-10-20")

    # All-player reference: average/SD of player sentiment (MIN_POSTS+ posts)
    # and of the first stat across its whole league table
    import pandas as pd
    means = df[df["player"].isin(counts[counts >= MIN_POSTS].index)].groupby("player").apply(wmean, include_groups=False)
    sent_ref = (float(means.mean()), float(means.std()))
    print(f"\n{len(df['player'].unique())} players with posts; {len(means)} have {MIN_POSTS}+ posts "
          f"(sentiment avg {sent_ref[0]:+.3f}, SD {sent_ref[1]:.3f})")
    first = STATS[0] if STATS else {}
    stat_ref = None
    if first.get("league_file") and os.path.exists(first["league_file"]):
        # Same reference group as sentiment: players with MIN_POSTS+ posts who
        # have played, so "SDs above average" means the same thing on both lines
        import unicodedata
        fold = lambda x: unicodedata.normalize("NFKD", str(x)).encode("ascii", "ignore").decode().lower()
        lg = pd.read_csv(first["league_file"])
        if "season_games" in lg:
            lg = lg[lg["season_games"] > 0]
        grp = {fold(n) for n in means.index}
        vals = lg[lg["player"].map(fold).isin(grp)][first["column"]].dropna()
        stat_ref = (float(vals.mean()), float(vals.std()))

    # 5. Summary: featured players, then the all-player top and bottom
    featured = df[df["player"].isin(PLAYERS)]
    summary_table(featured)
    z = ((means - sent_ref[0]) / sent_ref[1]).sort_values(ascending=False)
    print(f"\n── All players, {MIN_POSTS}+ posts: highest and lowest sentiment (SDs above avg) ──")
    print(pd.DataFrame({"posts": counts[z.index], "sentiment": means[z.index].round(3), "z": z.round(2)})
          .iloc[list(range(8)) + list(range(-8, 0))].to_string())

    # 6. Charts (featured players) — all saved into the same run folder as the CSV
    plot_comparison(featured, run_dir=run_dir)
    plot_over_time(featured, players=PLAYERS, run_dir=run_dir)
    plot_distribution(featured, run_dir=run_dir)
    plot_dimensions(featured, run_dir=run_dir)
    plot_weekly_mean(featured, run_dir=run_dir, season_start=SEASON_START,
                     stat_file=first.get("file"), stat=first.get("column", "bpm"),
                     stat_label=first.get("label", ""), stat_source=first.get("source", ""),
                     sent_ref=sent_ref, stat_ref=stat_ref)

    # 7. Interactive web app (app.html) in the same run folder
    method = describe_method()
    build_web_app(df, run_dir, season_start=SEASON_START, method=method, stats=STATS,
                  featured=PLAYERS, min_posts=MIN_POSTS)


    # 8. Data file for the sarahlytics site
    if SITE_DATA_PATH:
        export_site_data(df, run_dir, SITE_DATA_PATH, season_start=SEASON_START, method=method,
                         stats=STATS, featured=PLAYERS, min_posts=MIN_POSTS)

    print(f"\nDone! Charts and app.html saved to {run_dir}")
