import fs from "fs";
import path from "path";
import type { Metadata } from "next";
import Link from "next/link";
import Container from "@/app/_components/container";
import { meanSd, rankSigma, sigma } from "./nba-sentiment/_components/format";
import type { SentimentData } from "./nba-sentiment/_components/types";

export const metadata: Metadata = {
  title: "Sports Analytics · Sarah Fazio",
  description: "Projects at the intersection of numbers and sports.",
};

// Headline numbers for the project card, read from the daily data file at build time
function nbaSummary() {
  try {
    const file = path.join(process.cwd(), "public", "data", "nba-sentiment.json");
    const d: SentimentData = JSON.parse(fs.readFileSync(file, "utf-8"));
    const v = Object.keys(d.variants)[0];
    const key = d.stats[0]?.key;
    // Same Gap as the project page: DPM σ − Buzz σ (Buzz from its rank) among
    // players with enough posts; gaps from under 5 games are left out as too noisy
    const group = d.players
      .filter((p) => p.n >= d.min_posts && key && p.stats[key]?.last != null && p.stats[key].games > 0)
      .map((p) => ({ name: p.name, buzz: p.v[v].net, dpm: p.stats[key!].last as number, games: p.stats[key!].games }));
    const rankIn = (xs: number[], x: number) => 1 + xs.filter((y) => y > x).length;
    const buzzes = group.map((p) => p.buzz);
    const dpms = group.map((p) => p.dpm);
    const [mu, sd] = meanSd(dpms);
    const top = group
      .filter((p) => p.games >= 5)
      .map((p) => {
        const buzzRank = rankIn(buzzes, p.buzz);
        const dpmRank = rankIn(dpms, p.dpm);
        return { name: p.name, gap: (p.dpm - mu) / sd - rankSigma(buzzRank, buzzes.length), buzzRank, dpmRank };
      })
      .sort((a, b) => b.gap - a.gap)
      .slice(0, 5);
    return { posts: d.n_posts, players: d.players.length, span: d.span, top, statLabel: d.stats[0]?.label.replace(/^DARKO /, "") ?? "DPM" };
  } catch {
    return null;
  }
}

const ordinal = (n: number) => {
  const s = ["th", "st", "nd", "rd"];
  const v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
};

export default function SportsAnalytics() {
  const nba = nbaSummary();
  const lastName = (n: string) => n.split(" ").slice(-1)[0];

  return (
    <main className="mb-20">
      <Container>
        <div className="mb-8 max-w-2xl">
          <h1 className="mb-2 text-4xl font-bold tracking-tight text-black dark:text-white">Sports Analytics</h1>
          <p className="text-lg text-gray-600 dark:text-gray-400">Projects at the intersection of numbers and sports.</p>
        </div>

        <article className="grid grid-cols-1 items-center gap-6 rounded-lg bg-gray-100 p-5 dark:bg-gray-900 md:p-6 lg:grid-cols-5">
          {/* Cover: the live five most underrated, drawn natively */}
          <Link href="/sports-analytics/nba-sentiment" aria-label="Open How r/nba talks about NBA players"
            className="block rounded-lg bg-white p-5 shadow-sm transition-shadow hover:shadow-md dark:bg-gray-800 lg:col-span-3">
            <div className="mb-3 flex items-baseline justify-between">
              <span className="text-sm font-semibold text-black dark:text-white">Most underrated on r/nba</span>
              <span className="text-xs text-gray-600 dark:text-gray-400">by Gap{nba ? ` · ${nba.span}` : ""}</span>
            </div>
            {nba ? (
              <ol className="divide-y divide-gray-100 dark:divide-gray-700">
                {nba.top.map((p, i) => {
                  const w = (p.gap / nba.top[0].gap) * 100;
                  return (
                    <li key={p.name} className="flex items-center gap-3 py-2">
                      <span className="w-4 text-right text-xs tabular-nums text-gray-600 dark:text-gray-400">{i + 1}</span>
                      <span className="w-48 min-w-0">
                        <span className="block truncate font-medium text-black dark:text-white">{p.name}</span>
                        <span className="block text-xs text-gray-600 dark:text-gray-400">
                          {ordinal(p.dpmRank)} in {nba.statLabel} · {ordinal(p.buzzRank)} in Buzz
                        </span>
                      </span>
                      <span className="h-2 flex-1 rounded-full bg-gray-100 dark:bg-gray-700">
                        <span className="block h-2 rounded-full bg-blue-600 dark:bg-blue-400" style={{ width: `${w}%` }} />
                      </span>
                      <span className="w-14 text-right text-sm font-semibold tabular-nums">{sigma(p.gap)}</span>
                    </li>
                  );
                })}
              </ol>
            ) : (
              <p className="text-sm text-gray-600 dark:text-gray-400">Standings are updating.</p>
            )}
          </Link>

          <div className="lg:col-span-2">
            <div className="mb-3 flex flex-wrap gap-2">
              {["NBA", "Reddit", "Sentiment analysis", "Updated daily"].map((t) => (
                <span key={t} className="rounded bg-white px-2 py-1 text-xs font-medium text-gray-700 dark:bg-gray-800 dark:text-gray-300">{t}</span>
              ))}
            </div>
            <h2 className="mb-3 text-3xl font-bold leading-tight text-black dark:text-white">
              <Link href="/sports-analytics/nba-sentiment" className="hover:underline">How r/nba talks about NBA players</Link>
            </h2>
            <p className="mb-4 leading-relaxed text-gray-700 dark:text-gray-300">
              Daily sentiment analysis of r/nba posts, compared against on-court numbers. Where talk does (and doesn’t) match ball. 
            </p>
            {nba && (
              <dl className="mb-5 grid grid-cols-3 gap-3">
                {[
                  ["Posts", nba.posts.toLocaleString()],
                  ["Players", String(nba.players)],
                  ["Most underrated", nba.top[0] ? lastName(nba.top[0].name) : "—"],
                ].map(([k, v]) => (
                  <div key={k} className="rounded-lg bg-white p-3 dark:bg-gray-800">
                    <dt className="text-xs uppercase tracking-wide text-gray-600 dark:text-gray-400">{k}</dt>
                    <dd className="text-xl font-bold text-black dark:text-white">{v}</dd>
                  </div>
                ))}
              </dl>
            )}
            <Link href="/sports-analytics/nba-sentiment"
              className="inline-flex items-center gap-2 rounded-lg bg-gray-900 px-4 py-2 font-medium text-white transition-colors hover:bg-black dark:bg-white dark:text-black dark:hover:bg-gray-200">
              Explore the standings →
            </Link>
          </div>
        </article>

        <p className="mt-8 text-sm text-gray-600 dark:text-gray-400">More projects coming soon.</p>
      </Container>
    </main>
  );
}
