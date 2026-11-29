"""
dev.py
------
Live preview of the web app while you (or Claude) edit it.

    python dev.py            # then open http://localhost:8766/app.html

Rebuilds preview/app.html from the most recent run's data whenever
web_app_template.html, analyze.py, main.py or a stats/ CSV changes, and the
open page reloads itself, keeping your selected player, filters and sort.

It doesn't re-score posts: edits to scoring (sentiment.py, nba_lexicon.py,
scraper.py) need a full `python main.py` run, which writes a new run folder
that dev.py then picks up automatically. preview/ is scratch space, never a
run folder, so earlier output is never touched.
"""

import functools
import glob
import http.server
import importlib
import os
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
os.environ.setdefault("MPLBACKEND", "Agg")

PORT = 8766
PREVIEW = os.path.join(HERE, "preview")
WATCH = ["web_app_template.html", "*.py", "stats/*.csv", "output/*/nba_sentiment.csv"]


def latest_run() -> str | None:
    runs = [d for d in glob.glob("output/*/") if os.path.exists(os.path.join(d, "nba_sentiment.csv"))]
    return max(runs, key=os.path.getmtime) if runs else None


def build() -> None:
    import sys
    import pandas as pd
    # Reload every project module (dependencies first), so edits to any of
    # them are picked up — not just the ones imported directly here
    for name in ["sentiment", "nba_lexicon", "scraper", "llm_sentiment", "darko", "analyze", "main"]:
        if name in sys.modules:
            importlib.reload(sys.modules[name])
        else:
            importlib.import_module(name)
    import analyze
    import main

    run = latest_run()
    if not run:
        print("No run folder with nba_sentiment.csv yet — run `python main.py` first.")
        return
    df = pd.read_csv(os.path.join(run, "nba_sentiment.csv"))
    df.attrs["weighting"] = main.WEIGHTING if "weight" in df else "none"
    os.makedirs(PREVIEW, exist_ok=True)
    analyze.build_web_app(
        df, run, season_start=main.SEASON_START, method=main.describe_method(),
        stats=main.STATS, featured=main.PLAYERS, min_posts=main.MIN_POSTS,
        out_path=os.path.join(PREVIEW, "app.html"), live_reload=True,
    )
    with open(os.path.join(PREVIEW, "version.txt"), "w") as f:
        f.write(str(time.time()))
    print(f"[{time.strftime('%H:%M:%S')}] rebuilt preview from {run}")


def snapshot() -> dict:
    files = [f for pat in WATCH for f in glob.glob(pat)]
    return {f: os.path.getmtime(f) for f in files}


def serve() -> None:
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=PREVIEW)
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler).serve_forever()


if __name__ == "__main__":
    os.makedirs(PREVIEW, exist_ok=True)
    try:
        build()
    except Exception:
        traceback.print_exc()
    threading.Thread(target=serve, daemon=True).start()
    print(f"Live preview: http://localhost:{PORT}/app.html  (Ctrl-C to stop)")
    seen = snapshot()
    while True:
        time.sleep(0.7)
        now = snapshot()
        if now != seen:
            seen = now
            try:
                build()
            except Exception:
                traceback.print_exc()   # keep watching; fix the file and save again
