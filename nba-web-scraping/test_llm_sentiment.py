"""Scores 23 hand-labeled r/nba posts with Claude (llm_sentiment.py) and reports accuracy + cost.
Needs ANTHROPIC_API_KEY. Run: python test_llm_sentiment.py"""
import sys, time, warnings
warnings.filterwarnings("ignore")
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import llm_sentiment as L
CASES = [
    ("pos", "Yaxel Lendeborg", "I hate that people make fun of Yaxel Lendeborg for being a 24 year old rookie. It really rubs me the wrong way. 😡"),
    ("neg", "Marcus Smart", "[Highlight] Marcus Smart throws a punch and whiffs at Charles Bassey and gets thrown out immediately"),
    ("neg", "Marcus Smart", "[Charania] The NBA is suspending Houston Rockets guard Marcus Smart for three games for punching Golden State center Charles Bassey"),
    ("pos", "Nikola Jokic", "Nikola Jokic has 221 career games with a triple double. He has 213 career games with a dunk."),
    ("pos", "LeBron", "[Highlight] Philadelphia crowd cheers and rises to their feet after LeBron gets his 10th rebound and a triple double"),
    ("neu", "Jalen Williams", "[Charania] BREAKING: Oklahoma City's Jalen Williams has a dislocated left ankle and fractured fibula; Cason Wallace has a sprained wrist"),
    ("neu", "Brandon Ingram", "[Murray] Trent Redden said that Brandon Ingram had a partially torn Achilles' tendon, along with heel surgery."),
    ("pos", "LeBron James", "[Highlight] LeBron James with a Le Fuck You 3 from way, way downtown (with replays)"),
    ("pos", "Jokic", "“Washed” Jokic in three quarters tonight: 32/10/11/3 on 73 TS%"),
    ("pos", "Ty Jerome", "[Highlight] Ty Jerome logo heat check for a career high 41 points!"),
    ("pos", "Cade Cunningham", "Cade Cunningham in 2OT win vs the Wizards: Career High 52 PTS | 5 REB | 11 AST | 16/25 FG | 17/18 FT | 0 TURNOVERS"),
    ("neg", "Paul George", "The Paul George for Shai Gilgeous-Alexander trade is now officially the worst trade in American sports history"),
    ("neg", "Yaxel Lendeborg", "Yaxel Lendeborg has been one of the worst and most damaging defenders in the league so far. GSW has a 123.1 DRTG with him on the floor."),
    ("pos", "Steph", "Steph crossover Luka is overrated"),
    ("pos", "Stephen Curry", "Stephen Curry on the clutch win vs. Magic 41/6/6 on 69/50/100 shooting. Warriors win 7th straight!"),
    ("neg", "Sabonis", "[MacMahon & Windhorst] Sabonis wants out of Kings and if they can move him, they would. So he's not happy and it's a bad situation."),
    ("neg", "Nikola Jokic", "Nikola Jokic in the loss to the Thunder: 13/7/5 on 5/19 shooting (26%) team worst -20"),
    ("neg", "Dejounte Murray", "[Charania] Dejounte Murray will NOT play another minute for the New Orleans Pelicans this season. Murray intends to sit out until traded."),
    ("pos", "Kevin Durant", "Kevin Durant Exposes LeBron's Overrated Defense - 2017 NBA Finals (PART 1)"),
    ("neg", "Jeremiah Fears", "[Lowlight] Jeremiah Fears Fouls Khaman Maluach for No Reason Near End of 1st Half Suns vs Pelicans"),
    ("pos", "Wembanyama", "Wembanyama blocks Steph twice in one possession and the crowd goes crazy"),
    ("neu", "LeBron James", "LeBron James says he envisioned joining Knicks as free agent"),
    ("neu", "Stephen Curry", "The Warriors with a long list of injury report vs. the Phoenix Suns: Draymond, Steph, Podz, KP, Al, Bassey, Butler, and Moody No Stephen Curry (right knee), Draymond Green (lower back), Jimmy Butler III (right ACL), Moses Moody (Left Patellar)"),
]

import argparse
ap = argparse.ArgumentParser()
ap.add_argument("--model", default=L.MODEL, help="e.g. claude-opus-5-5, claude-haiku-5-5")
args = ap.parse_args()
client = L.make_client()
print(f"model: {args.model}")
right = 0; tin = tout = 0; t0 = time.time()
print(f"{'want':<5}{'Claude':>7}     target / text  ->  reason")
for want, target, text in CASES:
    r = L.score_post(client, text, target, model=args.model)
    ok = r["stance"][:3] == want
    right += ok; tin += r["input_tokens"]; tout += r["output_tokens"]
    print(f"{want:<5}{r['score']:+7.2f} {'✓' if ok else '✗':3}{'' if r['is_opinion'] else '[fact] '}{target}: {text[:60]}  ->  {r['reason']}")
n = len(CASES)
print(f"\nClaude {right}/{n} right · {(time.time()-t0)/n:.1f}s/post · avg {tin/n:.0f} input + {tout/n:.0f} output tokens/post")
pin, pout = L.PRICES.get(args.model, (4.00, 20.00))
cost = (tin * pin + tout * pout) / 1e6
print(f"cost of this test ${cost:.4f} · est. full run (7,600 posts) ${cost / n * 7600:.2f}, or ~${cost / n * 7600 / 2:.2f} via the Batches API")
