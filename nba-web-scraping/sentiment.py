"""
sentiment.py
------------
Scores a list of text records using VADER (Valence Aware Dictionary and
sEntiment Reasoner). VADER is tuned for social media text — it handles
slang, ALL CAPS, punctuation emphasis, and emoticons well, which makes it
a solid first pass for Reddit data.

VADER produces four scores per text:
  pos   — proportion of text that is positive
  neg   — proportion of text that is negative
  neu   — proportion of text that is neutral
  compound — normalized score from -1.0 (most negative) to +1.0 (most positive)

We use 'compound' as the primary signal.
  compound >= 0.05  → Positive
  compound <= -0.05 → Negative
  otherwise         → Neutral
"""

import pandas as pd
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer


# One shared analyzer instance (loading the lexicon is mildly expensive)
_analyzer = SentimentIntensityAnalyzer()
_ORIGINAL_LEXICON = dict(_analyzer.lexicon)


def use_nba_lexicon(enabled: bool = True) -> None:
    """
    Switch the basketball word overrides in nba_lexicon.py on or off.
    Off = plain VADER. Call before score_records().
    """
    _analyzer.lexicon = dict(_ORIGINAL_LEXICON)
    if enabled:
        from nba_lexicon import NBA_LEXICON
        _analyzer.lexicon.update(NBA_LEXICON)
        print(f"Using NBA lexicon: {len(NBA_LEXICON)} basketball word overrides")
    else:
        print("Using plain VADER lexicon")


# ── Player-name masking ───────────────────────────────────────────────────────
# Some player names are sentiment words to VADER ("Smart" +1.7, "Holiday" +1.7,
# "Coward" −2.0, "Moody" −1.5, "Love" +3.2), which skewed those players'
# scores. Before scoring, every player name is replaced with a neutral word.
# Only names are masked: "smart pass" still reads as praise.
import re as _re
import unicodedata as _ud

_NAME_RE_CI = None     # full names, case-insensitive
_NAME_RE_CS = None     # nicknames / last names, case-sensitive ("Smart", not "smart")
_PLACEHOLDER = "Player"


def _strip_accents(s: str) -> str:
    return _ud.normalize("NFKD", s).encode("ascii", "ignore").decode()


def set_name_mask(full_names: list[str], short_names: list[str]) -> None:
    """Names to hide from the scorer. Call before score_records()."""
    global _NAME_RE_CI, _NAME_RE_CS

    def alt(words, flags):
        parts = sorted({w for w in words if w and len(w) > 1}, key=len, reverse=True)
        if not parts:
            return None
        esc = [r"[\s-]+".join(_re.escape(x) for x in _re.split(r"[\s-]+", w.replace(".", "\x00")))
               .replace("\x00", r"\.?") for w in parts]
        return _re.compile(r"(?<![A-Za-z])(?:" + "|".join(esc) + r")(?:'s)?(?![A-Za-z])", flags)

    fulls = set(full_names) | {_strip_accents(n) for n in full_names}
    shorts = set(short_names) | {_strip_accents(n) for n in short_names}
    _NAME_RE_CI = alt(fulls, _re.IGNORECASE)
    _NAME_RE_CS = alt(shorts, 0)
    print(f"Masking {len(fulls)} full names and {len(shorts)} nicknames/last names before scoring")


def mask_names(text: str) -> str:
    if _NAME_RE_CI is not None:
        text = _NAME_RE_CI.sub(_PLACEHOLDER, text)
    if _NAME_RE_CS is not None:
        text = _NAME_RE_CS.sub(_PLACEHOLDER, text)
    return text


def score_text(text: str) -> dict:
    """
    Score a single string. Returns the four VADER scores plus a label.
    """
    scores = _analyzer.polarity_scores(mask_names(text))
    compound = scores["compound"]

    if compound >= 0.05:
        label = "positive"
    elif compound <= -0.05:
        label = "negative"
    else:
        label = "neutral"

    return {
        "vader_compound": compound,
        "vader_pos":      scores["pos"],
        "vader_neg":      scores["neg"],
        "vader_neu":      scores["neu"],
        "sentiment":      label,
    }


def score_records(records: list[dict]) -> pd.DataFrame:
    """
    Takes the raw list of dicts from scraper.py, scores each record,
    and returns a tidy DataFrame with all original fields + sentiment columns.

    Args:
        records: list of dicts (output of scraper.scrape_players)

    Returns:
        pd.DataFrame with added columns:
            vader_compound, vader_pos, vader_neg, vader_neu, sentiment
    """
    if not records:
        print("Warning: no records to score.")
        return pd.DataFrame()

    print(f"Scoring {len(records)} records...")
    rows = []
    for rec in records:
        row = dict(rec)
        row.update(score_text(rec["text"]))
        rows.append(row)

    df = pd.DataFrame(rows)

    # Convert unix timestamp to readable datetime
    df["created_at"] = pd.to_datetime(df["created_utc"], unit="s", utc=True)
    df["date"] = df["created_at"].dt.date

    print("Scoring complete.")
    print(df["sentiment"].value_counts().to_string())
    return df
