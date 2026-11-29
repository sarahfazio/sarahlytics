"""
llm_sentiment.py
----------------
Target-aware sentiment with Claude: "how does this post feel about <player>?"
— not "how negative are the words?". Handles posts that defend a player
("I hate that people make fun of X"), sarcasm ("'Washed' Jokic drops 32"),
facts vs. opinions (injury reports), and posts that mention other players.

Needs an Anthropic credential: ANTHROPIC_API_KEY in your environment, or a
profile from `ant auth login`. Each post is one API call (billed).
"""

import json

import anthropic

MODEL = "claude-opus-5-5"

# Models that accept server-side refusal fallbacks (Haiku doesn't)
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1", "claude-opus-5"}

# $ per million tokens (input, output), for cost estimates
PRICES = {"claude-opus-5-5": (4.00, 20.00), "claude-sonnet-5-5": (2.00, 10.00), "claude-haiku-5-5": (0.10, 0.50)}

SYSTEM = """You rate how an r/nba Reddit post feels about one specific NBA player.

Judge the sentiment TOWARD THAT PLAYER, not the overall tone of the post:
- A post defending the player against critics is positive toward him, even if it uses angry words about the critics.
- Praise for another player, or anger at refs, teams or fans, doesn't count unless it reflects on this player.
- Read basketball slang and sarcasm the way r/nba means them: "cooked", "nasty", "filthy", "Le F*** You 3" are usually praise; "washed" in scare quotes next to a great stat line is praise; "washed", "brick", "overrated" said plainly are criticism.
- A plain statement of fact (injury report, trade rumor, schedule, quote with no judgment) is neutral and not an opinion.
- A stat line is positive if it's clearly a good performance, negative if clearly a bad one, neutral if ordinary.

Return:
- stance: positive, neutral or negative toward the player
- score: from -1.0 (strongly negative toward the player) to 1.0 (strongly positive); 0 for neutral
- is_opinion: false if the post only reports facts or news about the player
- reason: one short sentence"""

SCHEMA = {
    "type": "object",
    "properties": {
        "stance": {"type": "string", "enum": ["positive", "neutral", "negative"]},
        "score": {"type": "number"},
        "is_opinion": {"type": "boolean"},
        "reason": {"type": "string"},
    },
    "required": ["stance", "score", "is_opinion", "reason"],
    "additionalProperties": False,
}


def make_client() -> anthropic.Anthropic:
    return anthropic.Anthropic()


def score_post(client: anthropic.Anthropic, text: str, player: str, model: str = MODEL) -> dict:
    """
    Returns {"stance", "score", "is_opinion", "reason", "input_tokens", "output_tokens"}.
    On a refusal, returns stance "neutral" with reason "refused".
    """
    extra = {}
    if model in FALLBACK_MODELS:
        # On a policy refusal, the API re-runs the request on a fallback model
        extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    response = client.beta.messages.create(
        model=model,
        max_tokens=2000,
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": f"Player: {player}\n\nPost:\n{text[:4000]}"}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        **extra,
    )
    usage = {"input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens}
    if response.stop_reason == "refusal":
        return {"stance": "neutral", "score": 0.0, "is_opinion": False, "reason": "refused", **usage}
    text_block = next(b.text for b in response.content if b.type == "text")
    out = json.loads(text_block)
    out["score"] = max(-1.0, min(1.0, float(out["score"])))
    return {**out, **usage}


# ── Scoring many posts, with a saved-score cache ──────────────────────────────
#
# Every score is saved to cache/llm_<model>.jsonl keyed by (post, player,
# model, prompt version), so re-runs only pay for posts not scored before.
# Big jobs go through the Message Batches API (half price, async, usually
# done within the hour); small top-ups use direct parallel calls.

import hashlib
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

PROMPT_VERSION = hashlib.sha1((SYSTEM + json.dumps(SCHEMA, sort_keys=True)).encode()).hexdigest()[:8]
BATCH_MIN = 50        # use the Batches API at or above this many unscored posts
WORKERS = 4           # parallel direct calls for small top-ups
POLL_SECONDS = 30


def _key(post_id: str, player: str, model: str) -> str:
    raw = f"{post_id}|{player}|{model}|{PROMPT_VERSION}"
    return hashlib.sha1(raw.encode()).hexdigest()[:40]   # also a valid batch custom_id


def _params(text: str, player: str, model: str) -> dict:
    return {
        "model": model,
        "max_tokens": 2000,
        "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": f"Player: {player}\n\nPost:\n{text[:4000]}"}],
        "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
    }


def _parse(message) -> dict:
    if message.stop_reason == "refusal":
        return {"stance": "neutral", "score": 0.0, "is_opinion": False, "reason": "refused"}
    out = json.loads(next(b.text for b in message.content if b.type == "text"))
    out["score"] = max(-1.0, min(1.0, float(out["score"])))
    return out


def _load_cache(path: str) -> dict:
    cache = {}
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                try:
                    row = json.loads(line)
                    cache[row["key"]] = row
                except ValueError:
                    pass
    return cache


def _run_batch(client, todo: dict, model: str, cache_dir: str, append) -> None:
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    pending_path = os.path.join(cache_dir, f"llm_{model}_pending_batch.json")
    batch_id = None
    if os.path.exists(pending_path):
        with open(pending_path) as f:
            batch_id = json.load(f)["batch_id"]
        print(f"Resuming unfinished batch {batch_id}")
    else:
        reqs = [Request(custom_id=k, params=MessageCreateParamsNonStreaming(**_params(t, p, model)))
                for k, (pid, p, t) in todo.items()]
        batch = client.messages.batches.create(requests=reqs)
        batch_id = batch.id
        with open(pending_path, "w") as f:
            json.dump({"batch_id": batch_id, "count": len(reqs)}, f)
        print(f"Submitted batch {batch_id} with {len(reqs)} posts (Batches API, half price)")

    while True:
        try:
            b = client.messages.batches.retrieve(batch_id)
        except (anthropic.APIConnectionError, anthropic.APITimeoutError, anthropic.InternalServerError) as e:
            # A dropped connection while checking status isn't a failed batch: wait and check again
            print(f"  [{time.strftime('%H:%M:%S')}] couldn't reach the API ({type(e).__name__}) — checking again shortly")
            time.sleep(POLL_SECONDS)
            continue
        c = b.request_counts
        done = c.succeeded + c.errored + c.canceled + c.expired
        total = done + c.processing
        print(f"  [{time.strftime('%H:%M:%S')}] batch {b.processing_status}: {done}/{total} done")
        if b.processing_status == "ended":
            break
        time.sleep(POLL_SECONDS)

    failed = 0
    for r in client.messages.batches.results(batch_id):
        if r.custom_id not in todo:
            continue
        if r.result.type == "succeeded":
            pid, player, _ = todo[r.custom_id]
            append(r.custom_id, pid, player, _parse(r.result.message))
        else:
            failed += 1
    os.remove(pending_path)
    if failed:
        print(f"  {failed} posts failed in the batch — they'll be retried on the next run")


def _run_direct(client, todo: dict, model: str, append) -> None:
    def one(k):
        pid, player, text = todo[k]
        return k, pid, player, _parse(client.messages.create(**_params(text, player, model)))
    with ThreadPoolExecutor(WORKERS) as pool:
        futures = [pool.submit(one, k) for k in todo]
        for i, f in enumerate(as_completed(futures), 1):
            try:
                append(*f.result())
            except Exception as e:   # keep going; failures are retried next run
                print(f"  a post failed ({type(e).__name__}): {e}")
            if i % 25 == 0:
                print(f"  {i}/{len(todo)} scored")


def score_records_llm(records: list[dict], model: str = "claude-haiku-5-5", cache_dir: str = "cache"):
    """
    Score each record's sentiment toward its player with Claude. Returns a
    DataFrame shaped like sentiment.score_records(): the score lands in
    `vader_compound` (kept as the column name the charts use), plus
    llm_stance, is_opinion, reason and scorer columns.
    """
    import pandas as pd

    if not records:
        return pd.DataFrame()
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, f"llm_{model}.jsonl")
    cache = _load_cache(path)

    todo = {}
    for rec in records:
        k = _key(rec["post_id"], rec["player"], model)
        if k not in cache:
            todo[k] = (rec["post_id"], rec["player"], rec.get("full_text") or rec["text"])
    print(f"Scoring {len(records)} posts with {model}: {len(records) - len(todo)} already saved, {len(todo)} new")

    if todo:
        client = anthropic.Anthropic(max_retries=6)
        with open(path, "a") as f:
            def append(k, pid, player, out):
                row = {"key": k, "post_id": pid, "player": player, "model": model,
                       "prompt_version": PROMPT_VERSION, **out}
                f.write(json.dumps(row) + "\n")
                f.flush()
                cache[k] = row
            if len(todo) >= BATCH_MIN:
                _run_batch(client, todo, model, cache_dir, append)
            else:
                _run_direct(client, todo, model, append)

    rows = []
    for rec in records:
        c = cache.get(_key(rec["post_id"], rec["player"], model))
        if not c:
            continue   # failed this time; retried next run
        s = float(c["score"])
        rows.append({**rec,
                     "vader_compound": s, "vader_pos": max(s, 0.0), "vader_neg": max(-s, 0.0),
                     "vader_neu": 1.0 - abs(s), "sentiment": c["stance"],
                     "llm_stance": c["stance"], "is_opinion": bool(c["is_opinion"]),
                     "reason": c.get("reason", ""), "scorer": model})
    df = pd.DataFrame(rows)
    df["created_at"] = pd.to_datetime(df["created_utc"], unit="s", utc=True)
    df["date"] = df["created_at"].dt.date
    missing = len(records) - len(rows)
    print(f"Scored {len(rows)} posts" + (f" ({missing} not scored yet — retried next run)" if missing else ""))
    print(df["sentiment"].value_counts().to_string())
    return df
