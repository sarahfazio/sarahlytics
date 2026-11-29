"""
analyze.py
----------
Aggregates scored data and produces charts for comparing NBA player sentiment.

Functions:
  save_data()       — save the scored DataFrame to CSV
  load_data()       — reload a previously saved CSV
  summary_table()   — mean sentiment scores per player
  plot_comparison() — bar chart comparing players by avg compound score
  plot_over_time()  — line chart of sentiment trend for one or more players
  plot_distribution() — histogram of compound score distribution per player
"""

import os
import unicodedata
from datetime import datetime
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import seaborn as sns

# Output directory for saved files
OUTPUT_DIR = "output"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ── Seaborn style ──────────────────────────────────────────────────────────────
sns.set_theme(style="darkgrid", palette="muted")


def _run_tag(posts_per_player: int | None, time_filter: str) -> str:
    """
    Builds a short tag encoding run parameters + timestamp, e.g.
    'allposts_year_20260415_143022' or '100posts_year_20260415_143022'
    Used as the per-run folder name so runs never overwrite each other.
    """
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    limit_label = "all" if posts_per_player is None else str(posts_per_player)
    return f"{limit_label}posts_{time_filter}_{ts}"


# ── Persistence ───────────────────────────────────────────────────────────────

def save_data(
    df: pd.DataFrame,
    posts_per_player: int,
    time_filter: str,
) -> tuple[str, str]:
    """
    Create a per-run subfolder and save the scored DataFrame there, e.g.
    output/100posts_year_20260415_143022/nba_sentiment.csv
    Never overwrites a previous run.
    Returns (tag, run_dir) so chart functions can save into the same folder.
    """
    tag = _run_tag(posts_per_player, time_filter)
    run_dir = os.path.join(OUTPUT_DIR, tag)
    os.makedirs(run_dir, exist_ok=True)
    path = os.path.join(run_dir, "nba_sentiment.csv")
    df.to_csv(path, index=False)
    print(f"Data saved to {path} ({len(df)} rows)")
    return tag, run_dir


def load_data(filename: str = "nba_sentiment.csv") -> pd.DataFrame:
    """Load a previously saved CSV back into a DataFrame."""
    path = os.path.join(OUTPUT_DIR, filename)
    df = pd.read_csv(path, parse_dates=["created_at", "date"])
    print(f"Loaded {len(df)} rows from {path}")
    return df


# ── Weighting ─────────────────────────────────────────────────────────────────
#
# Every per-player / per-week average below is a weighted mean using the
# "weight" column when present (add it with add_weights), else a plain mean.

def add_weights(df: pd.DataFrame, weighting: str = "log") -> pd.DataFrame:
    """
    Add a "weight" column used by every average in this module.
      "none"    — every post counts equally
      "sqrt"    — weight = √upvotes: a 10,000-upvote post counts 10x a
                  100-upvote post (keeps ~40% of the effective sample)
      "log"     — weight = log(1 + upvotes): gentler — 10,000 vs 100 is ~2x
      "upvotes" — weight = upvotes: a few viral posts dominate
    Posts with 0 or negative upvotes get weight 0 under "upvotes" and "log";
    a player whose posts all have weight 0 falls back to equal weights.
    """
    import numpy as np
    d = df.copy()
    up = d["score"].clip(lower=0).astype(float)
    if weighting == "none":
        d["weight"] = 1.0
    elif weighting == "sqrt":
        d["weight"] = np.sqrt(up)
    elif weighting == "log":
        d["weight"] = np.log1p(up)
    elif weighting == "upvotes":
        d["weight"] = up
    else:
        raise ValueError(f"Unknown weighting {weighting!r}; use 'none', 'sqrt', 'log' or 'upvotes'")
    d.attrs["weighting"] = weighting
    return d


def _w(g: pd.DataFrame) -> pd.Series:
    w = g["weight"] if "weight" in g else pd.Series(1.0, index=g.index)
    return w if w.sum() > 0 else pd.Series(1.0, index=g.index)


def wstats(g: pd.DataFrame, col: str = "vader_compound") -> pd.Series:
    """Weighted mean, SD, standard error, post count and effective sample size."""
    import numpy as np
    w, x = _w(g), g[col].astype(float)
    m = float(np.average(x, weights=w))
    sd = float(np.sqrt(np.average((x - m) ** 2, weights=w))) if len(x) > 1 else 0.0
    se = float(np.sqrt(((w ** 2) * (x - m) ** 2).sum()) / w.sum()) if len(x) > 1 else 0.0
    ess = float(w.sum() ** 2 / (w ** 2).sum())
    return pd.Series({"mean": m, "std": sd, "se": se, "count": len(x), "ess": ess})


def wmean(g: pd.DataFrame, col: str = "vader_compound") -> float:
    import numpy as np
    return float(np.average(g[col].astype(float), weights=_w(g)))


def wshare(g: pd.DataFrame, label: str) -> float:
    """Weighted % of posts with this sentiment label."""
    w = _w(g)
    return float(w[g["sentiment"] == label].sum() / w.sum() * 100)


def _wgroup(df: pd.DataFrame, keys) -> pd.DataFrame:
    return df.groupby(keys).apply(wstats, include_groups=False)


def weighting_label(df: pd.DataFrame) -> str:
    return {"sqrt": "weighted by √upvotes", "log": "weighted by log(1 + upvotes)", "upvotes": "weighted by upvotes",
            "none": "unweighted"}.get(df.attrs.get("weighting", "none"), "unweighted")


# ── Aggregation ───────────────────────────────────────────────────────────────

def summary_table(df: pd.DataFrame) -> pd.DataFrame:
    """
    Returns a summary DataFrame with one row per player, showing:
      - total mentions (posts + comments)
      - mean compound score (weighted if df has a "weight" column)
      - % positive, % neutral, % negative (share of weight)
      - effective_n: how many equally-weighted posts the weighted mean is worth
    """
    agg = df.groupby("player").apply(lambda g: pd.Series({
        "total_mentions": len(g),
        "avg_compound":   wmean(g),
        "pct_positive":   wshare(g, "positive"),
        "pct_neutral":    wshare(g, "neutral"),
        "pct_negative":   wshare(g, "negative"),
        "effective_n":    wstats(g)["ess"],
    }), include_groups=False).round(2).sort_values("avg_compound", ascending=False)

    print(f"\n── Sentiment Summary ({weighting_label(df)}) ─────────────────────")
    print(agg.to_string())
    return agg


# ── Plots ─────────────────────────────────────────────────────────────────────

def plot_comparison(df: pd.DataFrame, run_dir: str = OUTPUT_DIR, save: bool = True) -> None:
    """
    Horizontal bar chart: average VADER compound score per player.
    Bars are colored green (positive) or red (negative).
    """
    summary = df.groupby("player").apply(wmean, include_groups=False).sort_values()
    colors = ["#d62728" if v < 0 else "#2ca02c" for v in summary.values]

    fig, ax = plt.subplots(figsize=(8, max(4, len(summary) * 0.6)))
    bars = ax.barh(summary.index, summary.values, color=colors, edgecolor="white")
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_xlabel(f"Mean VADER Compound Score, {weighting_label(df)}  (–1 = negative, +1 = positive)")
    ax.set_title("NBA Player Sentiment Comparison (Reddit)", fontweight="bold")
    ax.bar_label(bars, fmt="%.3f", padding=3, fontsize=9)
    plt.tight_layout()

    if save:
        path = os.path.join(run_dir, "player_comparison.png")
        plt.savefig(path, dpi=150)
        print(f"Saved → {path}")
    plt.show()


def plot_over_time(
    df: pd.DataFrame,
    players: list[str] = None,
    window: int = 7,
    run_dir: str = OUTPUT_DIR,
    save: bool = True,
) -> None:
    """
    Line chart of rolling-average sentiment over time.

    Args:
        players: subset of players to plot (defaults to all)
        window:  rolling average window in days
        run_dir: folder to save into (from save_data)
    """
    if players is None:
        players = df["player"].unique().tolist()

    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])

    fig, ax = plt.subplots(figsize=(12, 5))

    for player in players:
        sub = (
            df[df["player"] == player]
            .groupby("date")
            .apply(wmean, include_groups=False)
            .sort_index()
        )
        if len(sub) < 2:
            continue
        rolled = sub.rolling(window=window, min_periods=1).mean()
        ax.plot(rolled.index, rolled.values, label=player, linewidth=2)

    ax.axhline(0, color="gray", linestyle="--", linewidth=0.8)
    ax.set_xlabel("Date")
    ax.set_ylabel(f"Avg Compound Score ({window}-day rolling)")
    ax.set_title("NBA Player Sentiment Over Time (Reddit)", fontweight="bold")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(interval=1))
    plt.xticks(rotation=30)
    ax.legend(loc="upper left", fontsize=9)
    plt.tight_layout()

    if save:
        path = os.path.join(run_dir, "sentiment_over_time.png")
        plt.savefig(path, dpi=150)
        print(f"Saved → {path}")
    plt.show()


def plot_distribution(df: pd.DataFrame, run_dir: str = OUTPUT_DIR, save: bool = True) -> None:
    """
    KDE / histogram of compound score distribution per player.
    Useful for spotting whether sentiment is polarized vs. mostly neutral.
    """
    players = df["player"].unique().tolist()
    fig, ax = plt.subplots(figsize=(10, 5))

    for player in players:
        g = df[df["player"] == player]
        sns.kdeplot(x=g["vader_compound"], weights=_w(g), ax=ax, label=player,
                    fill=True, alpha=0.25, linewidth=2)

    ax.axvline(0, color="black", linewidth=0.8, linestyle="--")
    ax.set_xlabel("VADER Compound Score")
    ax.set_title("Sentiment Score Distribution by Player (Reddit)", fontweight="bold")
    ax.legend(fontsize=9)
    plt.tight_layout()

    if save:
        path = os.path.join(run_dir, "score_distribution.png")
        plt.savefig(path, dpi=150)
        print(f"Saved → {path}")
    plt.show()


def plot_dimensions(df: pd.DataFrame, run_dir: str = OUTPUT_DIR, save: bool = True) -> None:
    """
    Scatter plot with two meaningful axes and bubble size as a third dimension:

      X axis — Praise ratio: pos / (pos + neg), ranging 0 (pure criticism)
                to 1 (pure praise). More interpretable than compound because
                it ignores neutral text entirely.

      Y axis — Total upvotes: sum of Reddit scores across all collected posts.
                A genuine engagement signal — reflects how much the community
                is actually interacting with content about each player,
                independent of how many posts we happened to collect.

      Bubble size — Polarization: std dev of compound scores. A large bubble
                means strong opinions in both directions (divisive player).
                A small bubble means consistently mild sentiment.

    The four natural quadrants:
      top-right    → high praise + high engagement  = beloved superstar
      top-left     → high criticism + high engagement = controversial / buzzy
      bottom-right → high praise + low engagement   = quietly liked
      bottom-left  → high criticism + low engagement = quietly disliked
    """
    # ── Aggregate per player (posts only for engagement metrics) ──────────────
    posts = df[df["source_type"] == "post"].copy()

    def praise_ratio(g):
        pos, neg = wmean(g, "vader_pos"), wmean(g, "vader_neg")
        total = pos + neg
        return pos / total if total > 0 else 0.5

    agg = posts.groupby("player").apply(
        lambda g: pd.Series({
            "praise_ratio":  praise_ratio(g),
            "total_upvotes": g["score"].sum(),
            "polarization":  wstats(g)["std"],
        }),
        include_groups=False,
    ).reset_index()

    # ── Scale bubble sizes to a readable range ────────────────────────────────
    min_size, max_size = 200, 2000
    pol = agg["polarization"]
    if pol.max() > pol.min():
        sizes = min_size + (pol - pol.min()) / (pol.max() - pol.min()) * (max_size - min_size)
    else:
        sizes = pd.Series([min_size] * len(agg))

    # ── Color by praise ratio (red → green) ───────────────────────────────────
    cmap = plt.cm.RdYlGn
    colors = cmap(agg["praise_ratio"].values)

    fig, ax = plt.subplots(figsize=(11, 8))

    scatter = ax.scatter(
        agg["praise_ratio"],
        agg["total_upvotes"],
        s=sizes,
        c=agg["praise_ratio"],
        cmap="RdYlGn",
        vmin=0, vmax=1,
        alpha=0.75,
        edgecolors="white",
        linewidths=0.8,
    )

    # Label each player
    for _, row in agg.iterrows():
        ax.annotate(
            row["player"],
            (row["praise_ratio"], row["total_upvotes"]),
            textcoords="offset points",
            xytext=(8, 4),
            fontsize=9,
        )

    # Reference line at praise_ratio = 0.5 (neutral)
    ax.axvline(0.5, color="gray", linestyle="--", linewidth=0.8, alpha=0.7)

    # Quadrant labels
    ymax = agg["total_upvotes"].max()
    ax.text(0.27, ymax * 0.97, "High criticism\nHigh engagement",  fontsize=8, color="gray", ha="center", va="top")
    ax.text(0.73, ymax * 0.97, "High praise\nHigh engagement",     fontsize=8, color="gray", ha="center", va="top")
    ax.text(0.27, ymax * 0.06, "High criticism\nLow engagement",   fontsize=8, color="gray", ha="center", va="bottom")
    ax.text(0.73, ymax * 0.06, "High praise\nLow engagement",      fontsize=8, color="gray", ha="center", va="bottom")

    plt.colorbar(scatter, ax=ax, label="Praise ratio (0 = criticism, 1 = praise)")
    ax.set_xlabel("Praise Ratio  (pos / (pos + neg))")
    ax.set_ylabel("Total Upvotes on Collected Posts")
    ax.set_title(
        "NBA Player Sentiment Dimensions (Reddit)\n"
        "Bubble size = polarization (larger = more divisive)",
        fontweight="bold",
    )

    fig.subplots_adjust(top=0.88, bottom=0.1, left=0.1, right=0.88)

    if save:
        path = os.path.join(run_dir, "sentiment_dimensions.png")
        plt.savefig(path, dpi=150, bbox_inches="tight")
        print(f"Saved → {path}")
    plt.show()


def plot_weekly_mean(df: pd.DataFrame, run_dir: str = OUTPUT_DIR, save: bool = True,
                     min_n: int = 5, season_start: str | None = None,
                     stat_file: str | None = None, stat: str = "bpm",
                     stat_label: str = "BPM", stat_source: str = "",
                     sent_ref: tuple[float, float] | None = None,
                     stat_ref: tuple[float, float] | None = None) -> None:
    """
    Small multiples: one panel per player showing the weekly mean compound
    score, with a ±1.96·SE band (how much the weekly mean could move by chance)
    and a gray all-player weekly mean for reference.

    If `season_start` ("YYYY-MM-DD") falls inside the data, a dashed vertical
    line marks it in every panel.

    If `stat_file` is given (CSV with date, player, games, <stat> columns — one
    row per player per snapshot date), that on-court stat (default BPM, a
    per-100-possession rate, not cumulative) is drawn in the SAME panel as the
    sentiment line. The two measures have different units, so instead of a
    second y-axis both are put on one shared scale: standard deviations from
    the 10-player average (sentiment: of all player-week means; stat: of all
    player-snapshot values). Raw values are kept in each panel title.

    Weeks are 7-day bins counted from the first post in the data. Hollow
    points = low sample (fewer than `min_n` posts that week, or fewer than 5
    games played for the stat). Panels are ordered by overall mean sentiment.
    """
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    BLUE, ORANGE, GRAY = "#2a78d6", "#eb6834", "#8a8984"
    INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e6e5e0", "#fcfcfb"
    short = stat_label.replace("DARKO ", "")

    d = df.copy()
    d["created_at"] = pd.to_datetime(d["created_at"], utc=True)
    start = d["created_at"].min().normalize()
    d["week"] = start + pd.to_timedelta((d["created_at"] - start).dt.days // 7 * 7, unit="D")

    weekly = _wgroup(d, ["player", "week"])
    overall = d.groupby("week").apply(wmean, include_groups=False)
    order = d.groupby("player").apply(wmean, include_groups=False).sort_values(ascending=False).index.tolist()

    season_ts = pd.Timestamp(season_start, tz="UTC") if season_start else None
    show_season = season_ts is not None and d["created_at"].min() <= season_ts <= d["created_at"].max()

    st = None
    if stat_file and os.path.exists(stat_file):
        st = pd.read_csv(stat_file)
        st["date"] = pd.to_datetime(st["date"], utc=True)
        st = st[st["games"] > 0].dropna(subset=[stat])
        st_as_of = pd.read_csv(stat_file)["date"].max()

    # Shared scale: identity for sentiment alone; z-scores when overlaying a stat
    if st is not None:
        # Both lines in standard deviations above the all-player average:
        # sentiment vs. every player with enough posts (sent_ref), the stat vs.
        # every player the stat covers (stat_ref). Falls back to these players.
        s_mu, s_sd = sent_ref or (weekly["mean"].mean(), weekly["mean"].std())
        b_mu, b_sd = stat_ref or (st[stat].mean(), st[stat].std())
        zs = lambda x: (x - s_mu) / s_sd
        zb = lambda x: (x - b_mu) / b_sd
        se_scale = 1 / s_sd
    else:
        zs = lambda x: x
        se_scale = 1

    ncols = 5
    nrows = -(-len(order) // ncols)

    with plt.style.context("default"):
        fig, axes = plt.subplots(nrows, ncols, figsize=(3.3 * ncols, 3.1 * nrows + 1.2),
                                 sharex=True, sharey=True, facecolor=SURFACE)
        axes = axes.ravel()

        for ax, player in zip(axes, order):
            w = weekly.loc[player]
            se = w["se"].fillna(0)
            ax.set_facecolor(SURFACE)
            ax.axhline(0, color=INK2, linewidth=0.8, zorder=1)
            if show_season:
                ax.axvline(season_ts, color=INK2, linewidth=1, linestyle=(0, (4, 3)), zorder=1)
            ax.plot(overall.index, zs(overall.values), color=GRAY, linewidth=1.5, zorder=2)
            ok = w["count"] >= 2
            ax.fill_between(w.index[ok], zs(w["mean"] - 1.96 * se)[ok], zs(w["mean"] + 1.96 * se)[ok],
                            color=BLUE, alpha=0.14, linewidth=0, zorder=2)
            ax.plot(w.index, zs(w["mean"]), color=BLUE, linewidth=2, zorder=3)
            big, small = w["count"] >= min_n, w["count"] < min_n
            ax.scatter(w.index[big], zs(w["mean"][big]), s=22, color=BLUE, edgecolors=SURFACE,
                       linewidths=1.5, zorder=4)
            ax.scatter(w.index[small], zs(w["mean"][small]), s=22, facecolors=SURFACE,
                       edgecolors=BLUE, linewidths=1.5, zorder=4)

            mean_all = wmean(d[d["player"] == player])
            line2 = f"{mean_all:+.2f} · {int(w['count'].sum())} posts"
            if st is not None:
                p = st[st["player"] == player].sort_values("date")
                if p.empty:
                    line2 += f" · {short} — (0 G)"
                    ax.text(0.97, 0.06, f"No games played → no {stat_label}", transform=ax.transAxes,
                            ha="right", fontsize=8, color=ORANGE)
                else:
                    last = p.iloc[-1]
                    line2 += f" · {short} {last[stat]:+.1f} ({int(last['games'])} G)"
                    ax.plot(p["date"], zb(p[stat]), color=ORANGE, linewidth=2, zorder=5)
                    full, thin = p["games"] >= 5, p["games"] < 5
                    ax.scatter(p["date"][full], zb(p[stat][full]), s=26, marker="s", color=ORANGE,
                               edgecolors=SURFACE, linewidths=1.5, zorder=6)
                    ax.scatter(p["date"][thin], zb(p[stat][thin]), s=26, marker="s",
                               facecolors=SURFACE, edgecolors=ORANGE, linewidths=1.5, zorder=6)
            ax.set_title(f"{player}\n{line2}", fontsize=9.5, color=INK, loc="left")

            ax.grid(axis="y", color=GRID, linewidth=0.8)
            ax.set_axisbelow(True)
            for side in ("top", "right"):
                ax.spines[side].set_visible(False)
            for side in ("left", "bottom"):
                ax.spines[side].set_color(GRID)
            ax.tick_params(colors=INK2, labelsize=8, length=0)

        for ax in axes[len(order):]:
            ax.set_visible(False)

        if st is not None:
            import math as _m
            vals = list(zs(weekly.loc[weekly["count"] >= min_n, "mean"])) + list(zb(st[stat])) + list(zs(overall))
            lo = max(-4, min(-1, _m.floor(min(vals)) - 0.5))
            hi = min(6, max(2, _m.ceil(max(vals)) + 0.5))
            axes[0].set_ylim(lo, hi)
            axes[0].set_yticks(list(range(_m.ceil(lo), _m.floor(hi) + 1)))
            for ax in axes[::ncols]:
                ax.set_ylabel("SDs above all-player avg", fontsize=8.5, color=INK2)
        else:
            axes[0].set_ylim(-0.5, 1)
            axes[0].set_yticks([-0.5, 0, 0.5, 1])
        axes[0].xaxis.set_major_locator(mdates.MonthLocator())
        axes[0].xaxis.set_major_formatter(mdates.DateFormatter("%b"))
        if show_season:
            axes[0].annotate("Season\nstarts", xy=(season_ts, axes[0].get_ylim()[1]), xytext=(4, -2),
                             textcoords="offset points", fontsize=8, color=INK2, va="top")

        handles = [
            Line2D([], [], color=BLUE, linewidth=2, marker="o", markersize=5,
                   markeredgecolor=SURFACE, label="Weekly mean sentiment"),
            Patch(facecolor=BLUE, alpha=0.14, label="±1.96 SE"),
            Line2D([], [], color=GRAY, linewidth=1.5, label="All players' weekly sentiment"),
        ]
        if st is not None:
            handles.append(Line2D([], [], color=ORANGE, linewidth=2, marker="s", markersize=5,
                                  markeredgecolor=SURFACE, label=stat_label))
        handles.append(Line2D([], [], color=INK2, linewidth=0, marker="o", markersize=5,
                              markerfacecolor=SURFACE,
                              label="Hollow = low sample (<5 posts / <5 games)"))
        if show_season:
            handles.append(Line2D([], [], color=INK2, linewidth=1, linestyle=(0, (4, 3)),
                                  label=f"Season starts ({season_ts:%b %d})"))

        span = f"{d['created_at'].min():%b %d} – {d['created_at'].max():%b %d, %Y}"
        if st is not None:
            title = (f"Sentiment ({weighting_label(df)}) vs. {stat_label} by player · r/nba posts, {span}\n"
                     f"Both in SDs above the all-player average (sentiment avg {s_mu:+.2f}, SD {s_sd:.2f} · "
                     f"{stat_label} avg {b_mu:+.1f}, SD {b_sd:.1f})")
            note = (f"{stat_label}: {stat_source or 'see STATS in main.py'}, through "
                    f"{pd.Timestamp(st_as_of):%b %d}. Panel titles: weighted mean sentiment · posts · "
                    f"latest {short} (games played).")
        else:
            title = f"Weekly mean VADER compound score ({weighting_label(df)}) by player · r/nba posts, {span}"
            note = None
        fig.suptitle(title, x=0.01, y=0.995, ha="left", va="top", fontsize=12,
                     fontweight="bold", color=INK, linespacing=1.5)
        fig.legend(handles=handles, loc="upper left",
                   bbox_to_anchor=(0.01, 0.995 - (0.075 if st is not None else 0.045)),
                   ncol=len(handles), frameon=False, fontsize=8.5, labelcolor=INK2)
        if note:
            fig.text(0.01, 0.01, note, fontsize=8, color=INK2)
        fig.subplots_adjust(left=0.05, right=0.99, bottom=0.07, top=0.82, hspace=0.45, wspace=0.12)

        if save:
            path = os.path.join(run_dir, "weekly_mean_by_player.png")
            fig.savefig(path, dpi=150, facecolor=SURFACE)
            print(f"Saved → {path}")
        plt.show()


# ── Interactive web app ───────────────────────────────────────────────────────

def build_web_app(
    df: pd.DataFrame,
    run_dir: str,
    season_start: str | None = None,
    stat_file: str | None = None,
    stat: str = "bpm",
    stat_label: str = "BPM",
    method: str = "",
    stats: list[dict] | None = None,
    featured: list[str] | None = None,
    min_posts: int = 10,
    out_path: str | None = None,
    live_reload: bool = False,
    min_n: int = 5,
    template: str = "web_app_template.html",
    data_only: bool = False,
):
    """
    Write a self-contained interactive page (app.html) into the run folder:
    sortable leaderboard, per-player weekly sentiment chart with hover
    tooltips and optional on-court stat overlays — `stats` is a list of
    {"file", "column", "label", "source", "league_file"} dicts the viewer
    picks between. Sentiment z-scores are vs. every player with at least
    `min_posts` posts; stat z-scores vs. every player in `league_file`
    (or the stat file itself). `featured` players are starred in the list.
    (falls back to stat_file/stat/stat_label) — on a shared standardized
    scale, no second axis), and a searchable list of the posts behind each
    number. All data is embedded, so the file opens straight from disk.
    """
    import json
    import math

    d = df.copy()
    d["created_at"] = pd.to_datetime(d["created_at"], utc=True)
    start = d["created_at"].min().normalize()
    d["week"] = start + pd.to_timedelta((d["created_at"] - start).dt.days // 7 * 7, unit="D")
    ms = lambda ts: int(pd.Timestamp(ts).timestamp() * 1000)
    clean = lambda v: None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)

    weighting = df.attrs.get("weighting", "none")
    if "weight" not in d:
        d["weight"] = 1.0
    plain = d.assign(weight=1.0)
    variants = {"plain": plain} if weighting == "none" else {weighting: d, "plain": plain}

    def variant_data(v: pd.DataFrame) -> dict:
        weekly = _wgroup(v, ["player", "week"])
        overall = v.groupby("week").apply(wmean, include_groups=False)
        stats_ = {name: (wstats(g), g) for name, g in v.groupby("player")}

        # Shrinkage (empirical Bayes): pull each player's average toward the
        # overall average in proportion to how little data they have, so a
        # 10-post fluke can't top the list. k = within-player variance /
        # real between-player variance, in effective posts.
        big = [(st_, g) for st_, g in stats_.values() if len(g) >= min_posts]
        if len(big) > 2:
            ess = pd.Series([st_["ess"] for st_, _ in big]); mean = pd.Series([st_["mean"] for st_, _ in big])
            var = pd.Series([st_["std"] ** 2 for st_, _ in big])
            s2 = float((var * ess).sum() / ess.sum())
            tau2 = max(float(mean.var() - (var / ess).mean()), 1e-4)
            mu = float((mean * ess).sum() / ess.sum()); k = s2 / tau2
        else:
            mu, k = 0.0, 0.0

        per = {}
        for name, (st_, g) in stats_.items():
            w = weekly.loc[name]
            adj = (st_["ess"] * st_["mean"] + k * mu) / (st_["ess"] + k)
            wt = _w(g)
            per[name] = {
                "mean": clean(adj), "raw_mean": clean(st_["mean"]),
                "sd": clean(st_["std"]) or 0.0, "ess": clean(st_["ess"]),
                # Net buzz: every post's score × its weight, summed — how much
                # AND how positively a player is talked about
                "net": float((g["vader_compound"] * wt).sum()),
                "pos_pct": wshare(g, "positive"), "neg_pct": wshare(g, "negative"),
                "weeks": [{"t": ms(t), "mean": clean(r["mean"]), "se": clean(r["se"]) or 0.0,
                           "n": int(r["count"])} for t, r in w.iterrows()],
            }
        ref = [per[n]["mean"] for n, (_, g) in stats_.items() if len(g) >= min_posts]
        ref = pd.Series(ref if len(ref) > 1 else [x["mean"] for x in per.values()])
        return {
            "players": per,
            "overall": [{"t": ms(t), "mean": clean(x)} for t, x in overall.items()],
            "overall_mean": wmean(v),
            "ref_mu": clean(ref.mean()), "ref_sd": clean(ref.std()), "ref_n": int(len(ref)),
        }

    vdata = {k: variant_data(v) for k, v in variants.items()}

    if stats is None:
        stats = [{"file": stat_file, "column": stat, "label": stat_label}] if stat_file else []
    loaded = []   # (spec, dataframe of rows with games > 0)
    for spec in stats:
        f = spec.get("file")
        if not f or not os.path.exists(f):
            print(f"  (skipping stat {spec.get('label')}: {f} not found)")
            continue
        t = pd.read_csv(f)
        t["date"] = pd.to_datetime(t["date"], utc=True)
        t = t[t["games"] > 0].dropna(subset=[spec["column"]])
        if len(t):
            lf = spec.get("league_file")
            ldf = pd.read_csv(lf) if lf and os.path.exists(lf) else None
            league = ldf[spec["column"]].dropna() if ldf is not None else t[spec["column"]]
            # current value for players without a history file (from the league table)
            fold = lambda x: unicodedata.normalize("NFKD", str(x)).encode("ascii", "ignore").decode().lower()
            current = ({fold(r.player): (float(getattr(r, spec["column"])), int(getattr(r, "season_games", 0) or 0))
                        for r in ldf.itertuples()} if ldf is not None else {})
            spec = {**spec, "_mu": float(league.mean()), "_sd": float(league.std()), "_n": int(len(league)),
                    "_current": current, "_fold": fold}
            loaded.append((spec, t))

    players = []
    for name, g in d.groupby("player"):
        rec = {
            "name": name,
            "n": int(len(g)),
            "upvotes": int(g["score"].sum()),
            "v": {k: vd["players"][name] for k, vd in vdata.items()},
            "stats": {},
        }
        for spec, t in loaded:
            col = spec["column"]
            ps = t[t["player"] == name].sort_values("date")
            rec["stats"][col] = {
                "series": [{"t": ms(r.date), "v": float(getattr(r, col)), "g": int(r.games)}
                           for r in ps.itertuples()],
                "last": float(ps[col].iloc[-1]) if len(ps) else None,
                "games": int(ps["games"].iloc[-1]) if len(ps) else 0,
            }
            if not len(ps):
                cur = spec["_current"].get(spec["_fold"](name))
                if cur and cur[1] > 0:
                    rec["stats"][col].update({"last": cur[0], "games": cur[1]})
        players.append(rec)

    posts = []
    for r in d.itertuples():
        title = getattr(r, "title", None)
        title = title if isinstance(title, str) and title else str(r.text)[:300]
        extra = str(r.text)[len(title):].strip() if str(r.text).startswith(title) else ""
        posts.append({
            "p": r.player, "s": round(float(r.vader_compound), 3), "u": int(r.score),
            "t": ms(r.created_at), "url": r.url,
            "title": title[:300], "extra": extra[:400],
        })
        why = getattr(r, "reason", None)
        if isinstance(why, str) and why:
            posts[-1]["why"] = why[:240]
            posts[-1]["extra"] = ""   # Claude reads the whole post; no per-sentence extract

    data = {
        "run": os.path.basename(os.path.normpath(run_dir)),
        "span": f"{d['created_at'].min():%b %d} – {d['created_at'].max():%b %d, %Y}",
        "n_posts": int(len(d)),
        "method": method,
        "min_n": min_n,
        "t0": ms(d["week"].min()),
        "t1": ms(d["created_at"].max()),
        "season_start": ms(pd.Timestamp(season_start, tz="UTC")) if season_start else None,
        "weighting": weighting,
        "variants": {k: {"overall": vd["overall"], "overall_mean": vd["overall_mean"],
                         "ref_mu": vd["ref_mu"], "ref_sd": vd["ref_sd"], "ref_n": vd["ref_n"]}
                     for k, vd in vdata.items()},
        "min_posts": min_posts,
        "featured": featured or [],
        "std": {

        },
        "stats": [{"key": spec["column"], "label": spec["label"], "source": spec.get("source", ""),
                   "mu": spec["_mu"], "sd": spec["_sd"], "n": spec["_n"],
                   "as_of": f"{t['date'].max():%b %d}"} for spec, t in loaded],
        "players": players,
        "posts": posts,
    }

    if data_only:
        return data

    with open(template, encoding="utf-8") as f:
        html = f.read()
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = html.replace("/*__DATA__*/null", payload, 1)
    if live_reload:
        # Dev preview only: reload when dev.py bumps version.txt next to the page
        html = html.replace("</body>", """<script>
(() => { let v = null;
  setInterval(async () => {
    try {
      const r = await fetch("version.txt", { cache: "no-store" }); const t = await r.text();
      if (v !== null && t !== v) location.reload(); v = t;
    } catch (e) {}
  }, 1000);
})();
</script>
</body>""", 1)
    path = out_path or os.path.join(run_dir, "app.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Saved → {path}  (open it in a browser)")
    return path


def export_site_data(df: pd.DataFrame, run_dir: str, out_path: str, **kwargs) -> str:
    """
    Write the app's data as JSON for the sarahlytics site (e.g.
    ../public/data/nba-sentiment.json). Same fields the standalone app uses.
    """
    import json
    import re as _re
    max_posts = kwargs.pop("max_posts_per_player", 30)
    data = build_web_app(df, run_dir, data_only=True, **kwargs)

    # Keep the file small enough for a web page: per player, the most-upvoted
    # posts plus his most positive and most negative, with short text fields
    by_player: dict[str, list] = {}
    for x in data["posts"]:
        by_player.setdefault(x["p"], []).append(x)
    kept = []
    for posts in by_player.values():
        if len(posts) > max_posts:
            top = sorted(posts, key=lambda x: -x["u"])[: max_posts - 10]
            pos = sorted(posts, key=lambda x: -x["s"])[:5]
            neg = sorted(posts, key=lambda x: x["s"])[:5]
            seen, posts = set(), []
            for x in top + pos + neg:
                if id(x) not in seen:
                    seen.add(id(x)); posts.append(x)
        kept.extend(posts)
    for x in kept:
        x.pop("extra", None)
        x["title"] = x["title"][:180]
        if "why" in x:
            x["why"] = x["why"][:200]
        m = _re.search(r"/comments/([a-z0-9]+)", x["url"])
        x["url"] = f"https://www.reddit.com/r/nba/comments/{m.group(1)}/" if m else x["url"]
    data["posts"] = kept
    data["posts_note"] = f"Up to {max_posts} posts per player: most upvoted, most positive and most negative."

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Saved site data → {out_path} ({os.path.getsize(out_path) / 1e6:.1f} MB)")
    return out_path
