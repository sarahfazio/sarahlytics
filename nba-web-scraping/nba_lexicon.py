"""
nba_lexicon.py
--------------
Basketball overrides for VADER's general-English word list.

VADER was built for general social media text, so ordinary basketball words
carry the wrong sentiment on r/nba: a "steal" or a "block" scores as strongly
negative, "nasty" and "insane" (praise for a play) score negative, and
"[Highlight]" in 3,000+ titles scores positive. These overrides were chosen by
ranking which lexicon words had the most impact on r/nba titles (count ×
valence) and fixing the ones whose basketball meaning differs.

Values use VADER's own scale (about -4 to +4). Single words only — VADER
looks tokens up one at a time, so phrases like "killed it" can't be targeted;
words that cut both ways are set to 0 rather than guessed.

Edit freely; set USE_NBA_LEXICON = False in main.py to score with plain VADER.
"""

# Game actions, labels and names that VADER mistakes for sentiment → neutral.
NEUTRAL = {
    # plays and stats
    "steal": 0.0, "steals": 0.0, "stolen": 0.0,
    "block": 0.0, "blocks": 0.0, "blocked": 0.0, "blocking": 0.0,
    "shoot": 0.0, "offensive": 0.0, "offense": 0.0, "defense": 0.0,
    "attack": 0.0, "attacks": 0.0, "attacking": 0.0,
    "slam": 0.0, "violation": 0.0, "cut": 0.0, "cutting": 0.0,
    "fakes": 0.0, "battle": 0.0, "battles": 0.0, "bomb": 0.0,
    "beating": 0.0, "tough": 0.0, "fire": 0.0,
    "play": 0.0, "played": 0.0, "playing": 0.0, "plays": 0.0,
    "free": 0.0,        # free agent / free throw
    "hand": 0.0,        # left hand, right hand
    # post labels (r/nba flair text in titles)
    "highlight": 0.0, "lowlight": 0.0, "lowlights": 0.0,
    # player / sponsor names VADER reads as words
    "fears": 0.0,       # Jeremiah Fears
    "grimes": 0.0,      # Quentin Grimes
    "ty": 0.0,          # Ty Jerome, Ty Lue
    "kia": 0.0,         # Kia MVP
    "l": 0.0,           # "took an L" / "Lebron L" — too ambiguous
    # injury news is bad news, not an opinion of the player
    "injury": 0.0, "injured": 0.0, "injuries": 0.0,
    # cut both ways ("killed it" vs "killed the team")
    "kill": 0.0, "kills": 0.0, "killed": 0.0, "killing": 0.0,
    "destroy": 0.0, "destroys": 0.0, "destroyed": 0.0,
}

# Milder than VADER's general meaning in a basketball context.
SOFTENED = {
    "miss": -0.4, "misses": -0.4, "missed": -0.4,     # missed shot / missed games
    "fake": -0.8,                                      # pump fake vs "fake toughness"
    "rejects": -0.5, "rejected": -0.5,                 # also means "blocked"
}

# Praise on r/nba that VADER scores negative or doesn't know.
PRAISE = {
    "nasty": 2.0, "sick": 1.8, "filthy": 2.0, "insane": 1.8, "crazy": 1.0,
    "unstoppable": 2.5, "unreal": 2.0, "savage": 1.5, "vicious": 1.0,
    "lethal": 1.5, "deadly": 1.0, "killer": 1.5,
    "clutch": 2.0, "goat": 2.5, "beast": 2.0, "monster": 1.5,
    "dagger": 1.5, "assassin": 1.5, "cooking": 1.5, "elite": 2.0,
    "underrated": 1.5, "buckets": 1.0,
}

# Criticism VADER doesn't know (or under-weights).
CRITICISM = {
    "brick": -1.5, "bricks": -1.5, "bricked": -1.5, "bricking": -1.5,
    "airball": -1.5, "airballs": -1.5, "airballed": -1.5,
    "washed": -2.0, "choker": -2.5, "overrated": -2.0,
    "trash": -2.0, "garbage": -2.0,
    "flopping": -1.5, "flopper": -1.8,
}

NBA_LEXICON = {**NEUTRAL, **SOFTENED, **PRAISE, **CRITICISM}
