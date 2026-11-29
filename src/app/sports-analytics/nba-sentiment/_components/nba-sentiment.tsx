"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { GAP_MEANINGFUL, buzz, gapWord, meanSd, ordinal, rankSigma, shortDate, sigma, signed } from "./format";
import type { Row, SentimentData } from "./types";
import { TalkVsPlay } from "./talk-vs-play";
import { WeekChart } from "./week-chart";

const DATA_URL = "/data/nba-sentiment.json";

type SortKey = "rank" | "name" | "mean" | "net" | "n" | "statLast" | "gap";
type PostSort = "neg" | "pos" | "up" | "new";

const smoothScroll = (): ScrollBehavior =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";

// Rows shown before "Show all" on phones and tablets
const FOLD = 15;
const panel = "bg-gray-100 dark:bg-gray-900 rounded-lg p-3 sm:p-5 md:p-6";
// Columns shown only from tablet width up, so phones get a table that fits
const wide = "hidden sm:table-cell";
const control =
  "rounded-md border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-2.5 py-1.5 text-sm placeholder:text-gray-500";
// Dropdowns: our own chevron with room around it, instead of the cramped native arrow
const select = `${control} appearance-none cursor-pointer pr-8 bg-no-repeat bg-[length:12px] bg-[position:right_0.65rem_center]`;
const chevron = {
  backgroundImage:
    "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 12' fill='none' stroke='%236b7280' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M3 4.5 6 7.5 9 4.5'/%3E%3C/svg%3E\")",
};

export function NbaSentiment() {
  const [data, setData] = useState<SentimentData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch(DATA_URL)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then(setData)
      .catch((e) => setError(String(e.message ?? e)));
  }, []);

  if (error)
    return (
      <p className="text-gray-600 dark:text-gray-400">
        The standings couldn&apos;t load ({error}). Try reloading the page.
      </p>
    );
  if (!data)
    return <div className={`${panel} h-[560px] animate-pulse`} aria-label="Loading standings" />;
  return <Explorer data={data} />;
}

function Explorer({ data }: { data: SentimentData }) {
  const variants = Object.keys(data.variants);
  const [variant, setVariant] = useState(variants[0]);
  const [statKey, setStatKey] = useState<string | null>(data.stats[0]?.key ?? null);
  const [minPosts, setMinPosts] = useState(data.min_posts);
  const [query, setQuery] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>(data.stats.length ? "gap" : "net");
  const [showAll, setShowAll] = useState(false);
  const [sortDir, setSortDir] = useState(-1);
  const [selected, setSelected] = useState<string | null>(null);
  const [postSort, setPostSort] = useState<PostSort>("up");
  const [postQuery, setPostQuery] = useState("");
  const [postLimit, setPostLimit] = useState(8);

  const vMeta = data.variants[variant];
  const stat = data.stats.find((s) => s.key === statKey) ?? null;

  // Every player, measured for the chosen average and stat
  const rows: Row[] = useMemo(() => {
    const base = data.players.map((p) => {
      const v = p.v[variant];
      const st = stat ? p.stats[stat.key] ?? null : null;
      return {
        name: p.name,
        n: p.n,
        mean: v.mean,
        raw: v.raw_mean,
        net: v.net,
        z: v.mean == null ? null : (v.mean - vMeta.ref_mu) / vMeta.ref_sd,
        posPct: v.pos_pct,
        negPct: v.neg_pct,
        weeks: v.weeks,
        stat: st,
        statLast: st?.last ?? null,
        statGames: st?.games ?? 0,
        statZ: null as number | null,
        buzzRank: null as number | null,
        statRank: null as number | null,
        buzzZ: null as number | null,
        gap: null as number | null,
      };
    });
    // The stat is measured against the same group as sentiment
    const group = base
      .filter((r) => r.n >= data.min_posts && r.statLast != null && r.statGames > 0)
      .map((r) => r.statLast as number);
    if (stat && group.length > 1) {
      const [mu, sd] = meanSd(group);
      // Gap = DPM σ − Buzz σ. Buzz is so skewed (a few stars far ahead) that its
      // SDs would call every star overrated, so its rank is spread onto a bell
      // curve first. A player outside the group is placed where he'd fall in it.
      const inGroup = base.filter((r) => r.n >= data.min_posts && r.statLast != null && r.statGames > 0);
      const buzzes = inGroup.map((r) => r.net);
      const rankIn = (xs: number[], x: number) => 1 + xs.filter((v) => v > x).length;
      for (const r of base) {
        const played = r.statLast != null && r.statGames > 0;
        r.statZ = played ? ((r.statLast as number) - mu) / sd : null;
        r.statRank = played ? rankIn(group, r.statLast as number) : null;
        r.buzzRank = rankIn(buzzes, r.net);
        r.buzzZ = rankSigma(r.buzzRank, buzzes.length);
        r.gap = r.statZ != null ? r.statZ - r.buzzZ : null;
      }
    }
    return base;
  }, [data, variant, stat, vMeta]);

  // Size of the group Gap ranks within
  const inGroupN = rows.filter((r) => r.n >= data.min_posts && r.statLast != null && r.statGames > 0).length;

  const statMuSd = useMemo(() => {
    const g = rows.filter((r) => r.n >= data.min_posts && r.statLast != null && r.statGames > 0).map((r) => r.statLast as number);
    return g.length > 1 ? meanSd(g) : null;
  }, [rows, data.min_posts]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = rows.filter(
      (r) => r.n >= minPosts && (!q || r.name.toLowerCase().includes(q)),
    );
    const key = sortKey === "rank" ? (stat ? "gap" : "net") : sortKey;
    return list.sort((a, b) => {
      // A gap from under 5 games is mostly noise: keep those below the rest
      if (key === "gap" && (a.statGames < 5) !== (b.statGames < 5)) return a.statGames < 5 ? 1 : -1;
      const x = a[key as keyof Row];
      const y = b[key as keyof Row];
      if (x == null) return 1;
      if (y == null) return -1;
      return (typeof x === "string" ? x.localeCompare(y as string) : (x as number) - (y as number)) * sortDir;
    });
  }, [rows, minPosts, query, sortKey, sortDir, stat]);

  // Start on the top row, or the player in the URL (#luka-doncic)
  const slug = (s: string) => s.normalize("NFKD").replace(/[^\w\s-]/g, "").trim().toLowerCase().replace(/\s+/g, "-");
  useEffect(() => {
    const fromHash = rows.find((r) => slug(r.name) === window.location.hash.slice(1));
    setSelected((cur) => cur ?? fromHash?.name ?? visible[0]?.name ?? null);
  }, [rows, visible]);

  const tableBox = useRef<HTMLDivElement>(null);
  const [jumpTo, setJumpTo] = useState<{ name: string; n: number } | null>(null);

  // jump: picked from somewhere else on the page (the scatter), so bring the
  // standings and the player's row into view too
  const pick = (name: string, jump = false) => {
    setSelected(name);
    setPostLimit(8);
    history.replaceState(null, "", `#${slug(name)}`);
    if (jump) {
      // Make sure the row is in the table: clear a search or filter that hides it
      if (!visible.some((r) => r.name === name)) { setQuery(""); setMinPosts(data.min_posts); }
      setJumpTo({ name, n: Date.now() });
    } else if (!window.matchMedia("(min-width: 1280px)").matches) {
      // Below desktop the panel sits under the table, so bring it into view
      requestAnimationFrame(() =>
        document.getElementById("player-panel")?.scrollIntoView({ behavior: smoothScroll(), block: "start" }));
    }
  };

  // After the table re-renders, scroll the page and the table to the picked row
  useEffect(() => {
    if (!jumpTo) return;
    const desktop = window.matchMedia("(min-width: 1280px)").matches;
    const tr = tableBox.current?.querySelector<HTMLElement>(`tr[data-player="${CSS.escape(jumpTo.name)}"]`);
    if (desktop) {
      // Table first, instantly (it's off screen), then one smooth page scroll:
      // two smooth scrolls at once make the browser overshoot
      const box = tableBox.current;
      if (tr && box) box.scrollTop = Math.max(0, tr.offsetTop - box.clientHeight / 2 + tr.offsetHeight / 2);
      document.getElementById("explorer")?.scrollIntoView({ behavior: smoothScroll(), block: "start" });
    } else {
      // Stacked layout: the player's details are what they came for
      document.getElementById("player-panel")?.scrollIntoView({ behavior: smoothScroll(), block: "start" });
    }
  }, [jumpTo]);

  const row = rows.find((r) => r.name === selected) ?? visible[0];

  const sortBy = (k: SortKey) => {
    if (k === sortKey) setSortDir(-sortDir);
    else {
      setSortKey(k);
      setSortDir(k === "name" ? 1 : -1);
    }
  };

  return (
    <div className="space-y-6">
      {/* Details line + average switch */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-gray-700 dark:text-gray-300">
          <b className="text-black dark:text-white">{data.span}</b> · {data.n_posts.toLocaleString()} posts about{" "}
          {data.players.length} players, each credited to the one player it&apos;s about
        </p>
      </div>

      <div id="explorer" className={`${panel} grid scroll-mt-4 grid-cols-1 gap-6 xl:grid-cols-[auto_minmax(0,1fr)]`}>
        {/* Standings */}
        <section aria-labelledby="standings-h" className="min-w-0">
          <div className="mb-3 flex items-baseline justify-between gap-3">
            <h2 id="standings-h" className="text-xl font-bold text-black dark:text-white">Standings</h2>
            <span className="text-sm text-gray-600 dark:text-gray-400">{visible.length} of {rows.length} players</span>
          </div>
          <div className="mb-3 flex flex-wrap items-center gap-2 text-sm text-gray-600 dark:text-gray-400">
            <label htmlFor="minp">At least</label>
            <select id="minp" className={select} style={chevron} value={minPosts} onChange={(e) => setMinPosts(Number(e.target.value))}>
              {[1, 5, 10, 25, 50, 100].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
            <span>posts</span>
            <input type="search" placeholder="Find a player" aria-label="Find a player" value={query}
              onChange={(e) => setQuery(e.target.value)} className={`${control} w-40`} />
          </div>

          <div ref={tableBox} className="relative rounded-md xl:max-h-[min(640px,calc(100vh-220px))] xl:overflow-auto">
            <table className="w-full border-collapse text-[13px] xl:w-auto">
              {/* Sticky header: background and bottom rule go on the cells (a sticky
                  <thead> doesn't paint them), and z-10 keeps row content like the
                  gap bars from drawing over it */}
              <thead className="sticky top-0 z-10">
                {/* Column groups: what r/nba says vs. how he plays */}
                <tr className="hidden text-xs font-semibold text-gray-700 dark:text-gray-300 sm:table-row">
                  <GroupTh span={2} />
                  <GroupTh span={3}>On r/nba</GroupTh>
                  {stat && <GroupTh span={1}>On court</GroupTh>}
                  {stat && <GroupTh span={1} />}
                </tr>
                <tr className="text-[11px] uppercase tracking-wide text-gray-600 dark:text-gray-400">
                  <Th onClick={() => sortBy("rank")} active={false} left>#</Th>
                  <Th onClick={() => sortBy("name")} active={sortKey === "name"} dir={sortDir} left>Player</Th>
                  <Th onClick={() => sortBy("mean")} active={sortKey === "mean"} dir={sortDir} sub="−1 to +1"
                    title="How positive the average post about him is, from −1 (very negative) to +1 (very positive). Players with only a few posts are pulled toward the overall average, so one post can't swing them.">Sentiment</Th>
                  <Th onClick={() => sortBy("net")} active={sortKey === "net"} dir={sortDir} sub="amount × tone"
                    title="How much and how positively he's talked about: each post's score × √upvotes, added up. Lots of popular, positive posts means high Buzz.">Buzz</Th>
                  <Th onClick={() => sortBy("n")} active={sortKey === "n"} dir={sortDir} className={wide}>Posts</Th>
                  {stat && <Th className={wide} onClick={() => sortBy("statLast")} active={sortKey === "statLast"} dir={sortDir} sub={stat.label.startsWith("DARKO") ? "pts/100" : "rating"}
                    title={`${stat.label}: points per 100 possessions he adds compared with an average player. Source: ${stat.source}.`}>{stat.label.replace(/^DARKO /, "")}</Th>}
                  {stat && <Th className={wide} onClick={() => sortBy("gap")} active={sortKey === "gap"} dir={sortDir} sub="play σ − talk σ"
                    title={`How far above average he plays (${stat.label}, in σ) minus how far above average he's talked about (Buzz rank, spread onto the same σ scale), among the ${inGroupN} players with ${data.min_posts}+ posts. Above 0: plays better than he's talked about. Below 0: talked about more than his play earns.`}>Gap</Th>}
                </tr>
              </thead>
              <tbody>
                {visible.map((r, i) => {
                  const on = row?.name === r.name;
                  const folded = !showAll && !query && i >= FOLD;
                  return (
                    <tr key={r.name} data-player={r.name}
                      onClick={() => pick(r.name)}
                      className={`${folded ? "hidden xl:table-row" : ""} cursor-pointer border-b border-gray-200 dark:border-gray-800 ${
                        on ? "bg-white dark:bg-gray-800" : "hover:bg-white/70 dark:hover:bg-gray-800/60"
                      }`}>
                      <td className={`py-3 sm:py-1.5 pl-1 pr-2 text-xs tabular-nums ${on ? "text-blue-600 dark:text-blue-400 font-semibold" : "text-gray-600 dark:text-gray-400"}`}>{i + 1}</td>
                      <td className="max-w-[120px] py-3 sm:py-1.5 pr-3 font-medium text-black dark:text-white sm:max-w-[175px]">
                        {/* A real button, so the row works by keyboard and screen reader.
                            Clicking anywhere on the row still picks it for mouse users. */}
                        <button type="button" title={r.name} aria-current={on ? "true" : undefined}
                          onClick={(e) => { e.stopPropagation(); pick(r.name); }}
                          className="block w-full truncate rounded-sm text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-600">
                          {r.name}
                        </button>
                      </td>
                      <td className="py-3 sm:py-1.5 pr-2 text-right tabular-nums" title={`Raw average ${signed(r.raw)} over ${r.n} posts`}>{signed(r.mean)}</td>
                      <td className="py-3 sm:py-1.5 pr-2 text-right font-semibold tabular-nums text-black dark:text-white">{buzz(r.net)}</td>
                      <td className={`${wide} py-3 sm:py-1.5 pr-2 text-right tabular-nums`}>{r.n}</td>
                      {stat && <td className={`${wide} py-3 sm:py-1.5 pr-2 text-right tabular-nums`}>{r.statLast == null || !r.statGames ? <span className="text-gray-600 dark:text-gray-400">—</span> : signed(r.statLast, 1)}</td>}
                      {stat && <td className={`${wide} py-3 sm:py-1.5 pr-1 text-right`}><GapCell gap={r.gap} thin={r.statGames < 5} /></td>}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {!query && visible.length > FOLD && (
            <button type="button" onClick={() => setShowAll(!showAll)}
              className="mt-3 w-full rounded-md border border-gray-300 bg-white py-2 text-sm font-medium hover:bg-gray-50 dark:border-gray-700 dark:bg-gray-800 dark:hover:bg-gray-700 xl:hidden">
              {showAll ? "Show fewer" : `Show all ${visible.length} players`}
            </button>
          )}
          <div className="mt-3 space-y-1 text-xs text-gray-600 dark:text-gray-400 xl:w-0 xl:min-w-full">
            <p><b className="text-gray-700 dark:text-gray-300">Buzz</b>: how much and how positively a player is talked about — each post&apos;s score × {variant === "plain" ? "1" : "√upvotes"}, summed. <b className="text-gray-700 dark:text-gray-300">Sentiment</b>: the average post, pulled toward the overall average when there are few posts (hover or tap-and-hold for the raw number).</p>
            {stat && <p className="hidden sm:block"><span className="inline-block h-2 w-3 rounded-sm bg-blue-600 align-middle dark:bg-blue-400" /> Gap above 0: plays better than he&apos;s talked about · <span className="inline-block h-2 w-3 rounded-sm bg-orange-500 align-middle dark:bg-orange-400" /> below 0: talked about more than his play earns. Faded: under 5 games.</p>}
          </div>
        </section>

        {/* Player */}
        {row && (
          <section id="player-panel" aria-labelledby="player-h" className="min-w-0 scroll-mt-4">
            <div className="mb-3 flex flex-wrap items-baseline justify-between gap-3">
              <h2 className="text-xl font-bold text-black dark:text-white">Week by week</h2>
              {data.stats.length > 0 && (
                <label className="flex items-center gap-2 text-sm text-gray-600 dark:text-gray-400">
                  Compare with
                  <select className={select} style={chevron} value={statKey ?? ""} onChange={(e) => setStatKey(e.target.value || null)}>
                    {data.stats.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                    <option value="">Nothing</option>
                  </select>
                </label>
              )}
            </div>
            <p className="sr-only" aria-live="polite">Showing {row.name}</p>
            <PlayerStrip row={row} rows={rows} minPosts={data.min_posts} statLabel={stat?.label ?? null} />
            <div className="rounded-lg bg-white p-2 dark:bg-gray-800">
              <WeekChart row={row} overall={vMeta.overall} t0={data.t0} t1={data.t1} seasonStart={data.season_start}
                minN={data.min_n} sentMu={vMeta.ref_mu} sentSd={vMeta.ref_sd}
                statMu={statMuSd?.[0] ?? null} statSd={statMuSd?.[1] ?? null} statLabel={stat?.label ?? null} />
            </div>
            <p className="mt-2 text-xs text-gray-600 dark:text-gray-400">
              {stat ? <>Both lines in standard deviations (σ) from the average player with {data.min_posts}+ posts. </> : null}
              Shaded: the range sentiment could land in by chance. Hollow dots: under {data.min_n} posts that week.
            </p>
            {stat && <StatCredit stat={stat} />}
          </section>
        )}
      </div>

      {/* Talk vs. play: every player at once */}
      {stat && (
        <section aria-labelledby="tvp-h" className={panel}>
          <div className="mb-1 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
            <h2 id="tvp-h" className="text-xl font-bold text-black dark:text-white">Talk vs. play</h2>
            <span className="text-sm text-gray-600 dark:text-gray-400">{rows.filter((r) => r.n >= data.min_posts && r.statZ != null && r.statGames >= 5).length} players with {data.min_posts}+ posts and 5+ games</span>
          </div>
          <p className="mb-3 max-w-3xl text-sm text-gray-700 dark:text-gray-300">
            Every player at once. Below the dashed line, he plays better than r/nba talks about him; above it, he&apos;s
            talked about more than his play earns. Click a dot to open that player.
          </p>
          <div className="rounded-lg bg-white p-2 dark:bg-gray-800">
            <TalkVsPlay rows={rows} minPosts={data.min_posts} statLabel={stat.label} selected={row?.name ?? null}
              onPick={(n) => pick(n, true)} />
          </div>
          <p className="mt-2 text-xs text-gray-600 dark:text-gray-400">
            Across: {stat.label} in standard deviations (σ) from the average player. Up: Buzz rank, spread onto the same σ
            scale (raw Buzz is too lopsided — a few stars are far ahead). Colors match the Gap column. The dashed line is where talk equals play; the purple line is
            how much talk players at each level actually get, on average — DPM explains only part of it, so the
            best fit is flatter than the dashed line.
          </p>
          <StatCredit stat={stat} />
        </section>
      )}

      {/* Posts */}
      {row && (
        <Posts data={data} player={row.name} sort={postSort} setSort={(s) => { setPostSort(s); setPostLimit(8); }}
          query={postQuery} setQuery={(q) => { setPostQuery(q); setPostLimit(8); }}
          limit={postLimit} more={() => setPostLimit(postLimit + 25)} />
      )}

      <details className={`${panel} text-sm text-gray-700 dark:text-gray-300`}>
        <summary className="cursor-pointer text-base font-bold text-black dark:text-white">How this is scored</summary>
        <p className="mt-3 max-w-3xl leading-relaxed">{data.method}</p>
        {data.posts_note && <p className="mt-2 max-w-3xl text-gray-600 dark:text-gray-400">{data.posts_note}</p>}
        {variants.length > 1 && (
          <div className="mt-4 flex flex-wrap items-center gap-2 text-sm text-gray-600 dark:text-gray-400">
            <span className="font-medium text-gray-800 dark:text-gray-200">Average posts</span>
            <div role="group" aria-label="Average" className="inline-flex gap-0.5 rounded-full border border-gray-300 bg-gray-100 p-0.5 dark:border-gray-700 dark:bg-gray-800">
              {variants.map((v) => (
                <button key={v} type="button" aria-pressed={v === variant} onClick={() => setVariant(v)}
                  className={`rounded-full px-3 py-1 font-medium transition-colors ${
                    v === variant ? "bg-white text-black shadow-sm dark:bg-gray-600 dark:text-white" : "hover:text-black dark:hover:text-white"
                  }`}>
                  {v === "plain" ? "Plain" : "Upvote-weighted"}
                </button>
              ))}
            </div>
            <span className="w-full text-xs">Upvote-weighted counts popular posts more (by √upvotes). Plain counts every post equally.</span>
          </div>
        )}
      </details>
    </div>
  );
}

// DARKO's terms ask for credit, a link and the games-through date
function StatCredit({ stat }: { stat: SentimentData["stats"][number] }) {
  const isDarko = /darko/i.test(stat.source);
  const href = isDarko ? "https://www.darko.app" : null;
  return (
    <p className="mt-1 text-xs text-gray-600 dark:text-gray-400">
      {isDarko ? stat.label.replace(/^DARKO /, "") : stat.label} from{" "}
      {href ? (
        <a href={href} target="_blank" rel="noopener noreferrer"
          className="font-medium text-gray-800 underline underline-offset-2 hover:text-black dark:text-gray-200 dark:hover:text-white">
          {isDarko ? "DARKO (darko.app)" : stat.source}
        </a>
      ) : stat.source}
      , games through {stat.as_of}. Used with credit for a noncommercial project.
    </p>
  );
}

function Th({ children, onClick, active, dir, left, title, sub, className = "" }: {
  children: React.ReactNode; onClick: () => void; active: boolean; dir?: number; left?: boolean; title?: string; sub?: string; className?: string;
}) {
  return (
    <th className={`bg-gray-100 pb-2 pt-1 pr-2 align-bottom font-semibold shadow-[inset_0_-1px_0_theme(colors.gray.300)] dark:bg-gray-900 dark:shadow-[inset_0_-1px_0_theme(colors.gray.700)] ${left ? "text-left" : "text-right"} ${className}`}
      aria-sort={active ? (dir! < 0 ? "descending" : "ascending") : undefined}>
      <div className={`flex items-start gap-1 ${left ? "" : "justify-end"}`}>
      <button type="button" onClick={onClick} className={`uppercase tracking-wide ${left ? "text-left" : "text-right"} ${active ? "text-black dark:text-white" : "hover:text-black dark:hover:text-white"}`}>
        {children}{active ? (dir! < 0 ? " ▾" : " ▴") : ""}
        {sub && <span className="block whitespace-nowrap text-[11px] font-normal normal-case tracking-normal text-gray-600 dark:text-gray-400">{sub}</span>}
      </button>
      {title && <Info label={typeof children === "string" ? children : "this column"}>{title}</Info>}
      </div>
    </th>
  );
}

// A small ⓘ that opens a definition on click or tap; Escape or a tap elsewhere closes it
function Info({ label, children }: { label: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("pointerdown", onDown); document.removeEventListener("keydown", onKey); };
  }, [open]);
  return (
    <span ref={ref} className="relative shrink-0 normal-case tracking-normal">
      <button type="button" aria-label={`What is ${label}?`} aria-expanded={open}
        onClick={(e) => { e.stopPropagation(); setOpen(!open); }}
        className="relative inline-flex h-3 w-3 items-center justify-center rounded-full border border-gray-400 text-[8px] font-semibold leading-none text-gray-600 before:absolute before:-inset-2 hover:border-gray-700 hover:text-black dark:border-gray-500 dark:text-gray-400 dark:hover:text-white">
        i
      </button>
      {open && (
        <span role="note" className="absolute right-0 top-6 z-20 block w-60 whitespace-normal rounded-md border border-gray-200 bg-white p-2.5 text-left text-xs font-normal leading-relaxed text-gray-700 shadow-md dark:border-gray-700 dark:bg-gray-800 dark:text-gray-200">
          {children}
        </span>
      )}
    </span>
  );
}

function GroupTh({ span, children }: { span: number; children?: React.ReactNode }) {
  return (
    <th colSpan={span} className="bg-gray-100 px-2 pt-1 text-center dark:bg-gray-900">
      {children && (
        <span className="block whitespace-nowrap border-b border-gray-300 pb-1 dark:border-gray-700">{children}</span>
      )}
    </th>
  );
}

function GapCell({ gap, thin }: { gap: number | null; thin: boolean }) {
  if (gap == null) return <span className="text-gray-600 dark:text-gray-400">—</span>;
  const w = Math.min(1, Math.abs(gap) / 3) * 50;
  return (
    <span className={`inline-flex items-center justify-end gap-2 ${thin ? "opacity-50" : ""}`} title={gapWord(gap) + (thin ? " · under 5 games" : "")}>
      <span className="relative h-2 w-10" aria-hidden>
        <span className="absolute inset-y-[-2px] left-1/2 w-px bg-gray-400" />
        <span className={`absolute inset-y-0 rounded-sm ${gap >= 0 ? "left-1/2 bg-blue-600 dark:bg-blue-400" : "right-1/2 bg-orange-500 dark:bg-orange-400"}`} style={{ width: `${w}%` }} />
      </span>
      <span className="w-12 text-right tabular-nums">{sigma(gap)}</span>
    </span>
  );
}

function PlayerStrip({ row, rows, minPosts, statLabel }: { row: Row; rows: Row[]; minPosts: number; statLabel: string | null }) {
  const pool = rows.filter((r) => r.n >= minPosts || r.name === row.name);
  const sentRank = [...pool].sort((a, b) => (b.mean ?? -9) - (a.mean ?? -9)).findIndex((r) => r.name === row.name) + 1;
  const buzzRank = [...pool].sort((a, b) => b.net - a.net).findIndex((r) => r.name === row.name) + 1;
  const tile = (label: string, value: string, sub: string, tone = "") => (
    <div className="min-w-0 rounded-lg bg-white px-3 py-2 dark:bg-gray-800 [&:last-child:nth-child(odd)]:col-span-2 sm:[&:last-child:nth-child(odd)]:col-span-1">
      <div className="truncate text-[11px] font-medium uppercase tracking-wide text-gray-600 dark:text-gray-400">{label}</div>
      <div className={`text-lg font-bold tabular-nums text-black dark:text-white ${tone}`}>{value}</div>
      <div className="truncate text-xs text-gray-600 dark:text-gray-400">{sub}</div>
    </div>
  );
  return (
    <div className="mb-3">
      <h3 id="player-h" className="mb-2 text-2xl font-bold tracking-tight text-black dark:text-white">{row.name}</h3>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {tile("Sentiment", signed(row.mean), `${sigma(row.z)} · ${ordinal(sentRank)}/${pool.length}`)}
        {tile("Buzz", buzz(row.net), `${ordinal(row.buzzRank ?? buzzRank)} most`)}
        {tile("Posts", String(row.n), `${row.negPct.toFixed(0)}% negative`)}
        {statLabel && tile("Gap", sigma(row.gap),
          row.gap == null || row.buzzRank == null ? "no rating" : `${ordinal(row.statRank!)} ${statLabel.replace(/^DARKO /, "")} · ${ordinal(row.buzzRank)} Buzz`,
          row.gap == null ? "" : row.gap >= GAP_MEANINGFUL ? "!text-blue-600 dark:!text-blue-400" : row.gap <= -GAP_MEANINGFUL ? "!text-orange-700 dark:!text-orange-400" : "")}
        {statLabel && tile(statLabel.replace(/^DARKO /, ""), row.statLast == null || !row.statGames ? "—" : signed(row.statLast, 1),
          row.statLast == null || !row.statGames ? "hasn't played" : `${sigma(row.statZ)} · ${row.statGames} gm`)}
      </div>
    </div>
  );
}

function Posts({ data, player, sort, setSort, query, setQuery, limit, more }: {
  data: SentimentData; player: string; sort: PostSort; setSort: (s: PostSort) => void;
  query: string; setQuery: (q: string) => void; limit: number; more: () => void;
}) {
  const mine = useMemo(() => data.posts.filter((x) => x.p === player), [data.posts, player]);
  const list = useMemo(() => {
    const q = query.trim().toLowerCase();
    const cmp = { neg: (a: typeof mine[0], b: typeof mine[0]) => a.s - b.s, pos: (a: typeof mine[0], b: typeof mine[0]) => b.s - a.s,
      up: (a: typeof mine[0], b: typeof mine[0]) => b.u - a.u, new: (a: typeof mine[0], b: typeof mine[0]) => b.t - a.t }[sort];
    return mine.filter((x) => !q || x.title.toLowerCase().includes(q)).sort(cmp);
  }, [mine, sort, query]);

  return (
    <section aria-labelledby="posts-h" className={panel}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 id="posts-h" className="text-xl font-bold text-black dark:text-white">
          Posts about {player} <span className="text-base font-normal text-gray-600 dark:text-gray-400">· {list.length}</span>
        </h2>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <label htmlFor="psort" className="text-gray-600 dark:text-gray-400">Sort</label>
          <select id="psort" className={select} style={chevron} value={sort} onChange={(e) => setSort(e.target.value as PostSort)}>
            <option value="up">Most upvoted</option>
            <option value="neg">Most negative</option>
            <option value="pos">Most positive</option>
            <option value="new">Newest</option>
          </select>
          <input type="search" placeholder="Search titles" aria-label="Search post titles" value={query}
            onChange={(e) => setQuery(e.target.value)} className={`${control} w-48`} />
        </div>
      </div>
      {list.length === 0 ? (
        <p className="py-4 text-gray-600 dark:text-gray-400">
          {query ? <>Nothing matches “{query}”. Clear the search to see all {mine.length}.</> : "No posts."}
        </p>
      ) : (
        <ul className="divide-y divide-gray-200 dark:divide-gray-800">
          {list.slice(0, limit).map((x) => (
            <li key={x.url + x.p} className="grid grid-cols-[3.5rem_minmax(0,1fr)_auto] gap-x-4 py-3">
              <span className={`text-base font-bold tabular-nums ${x.s >= 0.05 ? "text-blue-700 dark:text-blue-400" : x.s <= -0.05 ? "text-orange-700 dark:text-orange-400" : "text-gray-600 dark:text-gray-400"}`}
                title={x.s >= 0.05 ? "Positive" : x.s <= -0.05 ? "Negative" : "Neutral"}>
                {signed(x.s)}
              </span>
              <div className="min-w-0">
                <a href={x.url} target="_blank" rel="noopener noreferrer" className="font-medium text-black hover:underline dark:text-white">{x.title}</a>
                {x.why && <p className="mt-0.5 text-sm text-gray-600 dark:text-gray-400"><span className="text-gray-600 dark:text-gray-400">Why: </span>{x.why}</p>}
              </div>
              <div className="text-right text-xs text-gray-600 dark:text-gray-400">
                <div className="font-semibold tabular-nums text-gray-800 dark:text-gray-200">{x.u.toLocaleString()} up</div>
                {shortDate(x.t)}
              </div>
            </li>
          ))}
        </ul>
      )}
      {list.length > limit && (
        <button type="button" onClick={more}
          className="mt-3 rounded-full border border-gray-300 bg-white px-4 py-1.5 text-sm font-medium hover:bg-gray-50 dark:border-gray-700 dark:bg-gray-800 dark:hover:bg-gray-700">
          {list.length - limit} more
        </button>
      )}
    </section>
  );
}
