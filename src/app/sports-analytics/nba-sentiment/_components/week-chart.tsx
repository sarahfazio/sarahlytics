"use client";

import { useEffect, useRef, useState } from "react";
import { shortDate, signed } from "./format";
import type { Row, VariantMeta } from "./types";

type Props = {
  row: Row;
  overall: VariantMeta["overall"];
  t0: number;
  t1: number;
  seasonStart: number | null;
  minN: number;
  // Both lines in SDs above the average player
  sentMu: number;
  sentSd: number;
  statMu: number | null;
  statSd: number | null;
  statLabel: string | null;
};


const sg = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}σ`;

export function WeekChart(p: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<{ x: number; y: number; t: number } | null>(null);

  // Draw at the container's real width so text stays a readable size on phones
  const [W, setW] = useState(720);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(280, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const small = W < 500;
  const sq = small ? 4 : 6; // DPM marker size
  const H = small ? 260 : Math.min(360, Math.round(W * 0.48));
  // Right margin holds the line labels
  const M = { l: small ? 36 : 44, r: small ? 66 : 78, t: 18, b: 26 };
  const IW = W - M.l - M.r;
  const IH = H - M.t - M.b;

  const overlay = p.statLabel != null && p.statMu != null && !!p.statSd;
  const statShort = p.statLabel?.replace(/^DARKO /, "") ?? "";
  const zs = (v: number) => (overlay ? (v - p.sentMu) / p.sentSd : v);
  const zb = (v: number) => (v - (p.statMu ?? 0)) / (p.statSd || 1);
  const x = (t: number) => M.l + ((t - p.t0) / (p.t1 - p.t0)) * IW;

  const weeks = p.row.weeks.filter((w) => w.mean != null) as (typeof p.row.weeks[number] & { mean: number })[];
  const stat = overlay && p.row.stat ? p.row.stat.series.filter((s) => s.g > 0) : [];
  const overall = p.overall.filter((o) => o.mean != null) as { t: number; mean: number }[];

  // One y-range: fit the data, within reason
  let y0 = -0.6;
  let y1 = 1;
  if (overlay) {
    const vals = [
      ...weeks.filter((w) => w.n >= p.minN).map((w) => zs(w.mean)),
      ...stat.map((s) => zb(s.v)),
      ...overall.map((o) => zs(o.mean)),
    ];
    y0 = Math.max(-4, Math.min(-1, Math.floor(Math.min(...vals, 0)) - 0.5));
    y1 = Math.min(6, Math.max(2, Math.ceil(Math.max(...vals, 0)) + 0.5));
  }
  const y = (v: number) => M.t + (1 - (Math.max(y0, Math.min(y1, v)) - y0) / (y1 - y0)) * IH;
  const ticks: number[] = [];
  if (overlay) for (let v = Math.ceil(y0); v <= Math.floor(y1); v++) ticks.push(v);
  else ticks.push(-0.5, 0, 0.5, 1);

  const months: number[] = [];
  const d = new Date(p.t0);
  d.setUTCDate(1);
  d.setUTCMonth(d.getUTCMonth() + 1);
  for (; d.getTime() <= p.t1; d.setUTCMonth(d.getUTCMonth() + 1)) months.push(d.getTime());

  // Chance range only where a week has enough posts to mean something
  const band = weeks.filter((w) => w.n >= p.minN);
  const bandPts =
    band.length > 1
      ? [
          ...band.map((w) => `${x(w.t)},${y(zs(w.mean + 1.96 * w.se))}`),
          ...band
            .slice()
            .reverse()
            .map((w) => `${x(w.t)},${y(zs(w.mean - 1.96 * w.se))}`),
        ].join(" ")
      : "";

  // Labels at the right end of each line, nudged apart so they don't collide
  const ends: { key: string; text: string; y: number; cls: string }[] = [];
  if (weeks.length) ends.push({ key: "s", text: "Sentiment", y: y(zs(weeks[weeks.length - 1].mean)), cls: "fill-blue-600 dark:fill-blue-400 font-semibold" });
  if (stat.length) ends.push({ key: "d", text: statShort, y: y(zb(stat[stat.length - 1].v)), cls: "fill-gray-900 dark:fill-gray-100 font-semibold" });
  if (overall.length) ends.push({ key: "o", text: "All players", y: y(zs(overall[overall.length - 1].mean)), cls: "fill-gray-500 dark:fill-gray-400" });
  ends.sort((a, b) => a.y - b.y);
  for (let i = 1; i < ends.length; i++) ends[i].y = Math.max(ends[i].y, ends[i - 1].y + 14);

  const nearest = <T extends { t: number }>(arr: T[], t: number) =>
    arr.reduce((b, a) => (Math.abs(a.t - t) < Math.abs(b.t - t) ? a : b), arr[0]);

  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const r = (e.currentTarget.ownerSVGElement as SVGSVGElement).getBoundingClientRect();
    const t = p.t0 + ((e.clientX - r.left) - M.l) / IW * (p.t1 - p.t0);
    const b = box.current!.getBoundingClientRect();
    setHover({ x: e.clientX - b.left, y: e.clientY - b.top, t });
  };

  const hw = hover && weeks.length ? nearest(weeks, hover.t) : null;
  const ho = hover && overall.length ? nearest(overall, hover.t) : null;
  const hs = hover && stat.length ? nearest(stat, hover.t) : null;
  const showStat = hs && hover && Math.abs(hs.t - hover.t) < 5 * 86400000;
  const boxW = box.current?.clientWidth ?? 600;
  const tipLeft = hover ? Math.min(boxW - 176, hover.x > boxW / 2 ? hover.x - 14 - 176 : hover.x + 14) : 0;

  // Text version of the chart: each week, plus the latest DPM as of that week's end
  const WEEK = 7 * 86400000;
  const tableRows = weeks.map((w) => {
    const s = [...stat].reverse().find((v) => v.t < w.t + WEEK);
    return { w, s };
  });

  return (
    <>
    <div ref={box} className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} className="block h-auto w-full touch-pan-y" role="img"
        aria-label={`${p.row.name}: weekly sentiment${overlay ? ` and ${p.statLabel}` : ""}`}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)}
              className={v === 0 ? "stroke-gray-400 dark:stroke-gray-500" : "stroke-gray-100 dark:stroke-gray-700"} />
            <text x={M.l - 8} y={y(v) + 4} textAnchor="end" fontSize="12"
              className={v === 0 ? "fill-gray-600 dark:fill-gray-300" : "fill-gray-500 dark:fill-gray-400"}>
              {overlay ? (v === 0 ? "avg" : sg(v).replace(".0", "")) : signed(v, 1)}
            </text>
          </g>
        ))}
        {overlay && (
          <>
            <text x={M.l + 6} y={M.t + 4} fontSize="11" className="fill-gray-500 dark:fill-gray-400">↑ better{small ? "" : " than average"}</text>
            <text x={M.l + 6} y={M.t + IH - 6} fontSize="11" className="fill-gray-500 dark:fill-gray-400">↓ worse{small ? "" : " than average"}</text>
          </>
        )}
        {months.map((m) => (
          <text key={m} x={x(m)} y={H - 6} textAnchor="middle" fontSize="12" className="fill-gray-500 dark:fill-gray-400">
            {new Date(m).toLocaleDateString("en-US", { month: "short", timeZone: "UTC" })}
          </text>
        ))}
        {p.seasonStart && p.seasonStart >= p.t0 && p.seasonStart <= p.t1 && (
          <g>
            <line x1={x(p.seasonStart)} x2={x(p.seasonStart)} y1={M.t - 4} y2={M.t + IH}
              strokeDasharray="2 3" className="stroke-gray-400" />
            <text x={x(p.seasonStart) + 5} y={M.t + 4} fontSize="11" className="fill-gray-500 dark:fill-gray-400">Opening night</text>
          </g>
        )}
        {bandPts && <polygon points={bandPts} className="fill-blue-600/[0.07] dark:fill-blue-400/10" />}
        <polyline fill="none" strokeWidth={1.5} className="stroke-gray-300 dark:stroke-gray-600"
          points={overall.map((o) => `${x(o.t)},${y(zs(o.mean))}`).join(" ")} />
        <polyline fill="none" strokeWidth={2.5} strokeLinejoin="round" className="stroke-blue-600 dark:stroke-blue-400"
          points={weeks.map((w) => `${x(w.t)},${y(zs(w.mean))}`).join(" ")} />
        {weeks.map((w) => (
          <circle key={w.t} cx={x(w.t)} cy={y(zs(w.mean))} r={hw?.t === w.t ? 5.5 : 4} strokeWidth={1.5}
            className={w.n < p.minN
              ? "fill-white dark:fill-gray-800 stroke-blue-600 dark:stroke-blue-400"
              : "fill-blue-600 dark:fill-blue-400 stroke-white dark:stroke-gray-800"} />
        ))}
        {stat.length > 0 && (
          <>
            <polyline fill="none" strokeWidth={2} strokeDasharray="6 4" strokeLinejoin="round"
              className="stroke-gray-900 dark:stroke-gray-100"
              points={stat.map((s) => `${x(s.t)},${y(zb(s.v))}`).join(" ")} />
            {stat.map((s) => (
              <rect key={s.t} x={x(s.t) - sq / 2} y={y(zb(s.v)) - sq / 2} width={sq} height={sq} strokeWidth={small ? 1 : 1.5}
                className="fill-gray-900 stroke-white dark:fill-gray-100 dark:stroke-gray-800" />
            ))}
          </>
        )}
        {ends.map((e) => (
          <text key={e.key} x={W - M.r + 6} y={e.y + 4} fontSize={small ? 11 : 12} className={e.cls}>{e.text}</text>
        ))}
        {overlay && stat.length === 0 && (
          <text x={W - M.r} y={M.t + IH - 22} textAnchor="end" fontSize="12" className="fill-gray-500 dark:fill-gray-400">
            No games yet, so no {statShort}
          </text>
        )}
        {hw && <line x1={x(hw.t)} x2={x(hw.t)} y1={M.t} y2={M.t + IH} className="stroke-gray-300 dark:stroke-gray-600" />}
        <rect x={M.l} y={M.t} width={IW} height={IH} fill="transparent"
          onPointerMove={onMove} onPointerDown={onMove}
          onPointerLeave={(e) => { if (e.pointerType === "mouse") setHover(null); }} />
      </svg>

      {hover && hw && (
        <div
          className="pointer-events-none absolute z-10 w-44 rounded-md border border-gray-200 bg-white/95 px-2.5 py-1.5 text-xs shadow-md dark:border-gray-700 dark:bg-gray-800/95"
          style={{ left: Math.max(0, tipLeft), top: Math.max(0, hover.y - 40) }}
        >
          <div className="mb-1 font-semibold text-black dark:text-white">Week of {shortDate(hw.t)}</div>
          <Line dot="bg-blue-600 dark:bg-blue-400" label="Sentiment" value={overlay ? sg(zs(hw.mean)) : signed(hw.mean)}
            note={`${overlay ? `avg post ${signed(hw.mean)} · ` : ""}${hw.n} post${hw.n === 1 ? "" : "s"}`} />
          {showStat && hs && (
            <Line dot="bg-gray-900 dark:bg-gray-100" label={statShort} value={sg(zb(hs.v))}
              note={`${signed(hs.v, 1)} pts/100 · ${hs.g} games`} />
          )}
          {ho && <Line dot="bg-gray-300 dark:bg-gray-600" label="All players" value={overlay ? sg(zs(ho.mean)) : signed(ho.mean)} />}
        </div>
      )}
    </div>
    <details className="mt-2 px-1 text-xs text-gray-700 dark:text-gray-300">
      <summary className="cursor-pointer font-medium text-gray-700 hover:text-black dark:text-gray-300 dark:hover:text-white">Show the numbers</summary>
      <div className="mt-2 max-h-72 overflow-auto">
        <table className="w-full border-collapse tabular-nums">
          <caption className="sr-only">{p.row.name}, week by week</caption>
          <thead>
            <tr className="border-b border-gray-200 text-left text-gray-600 dark:border-gray-700 dark:text-gray-400">
              <th scope="col" className="py-1 pr-2 font-medium">Week of</th>
              <th scope="col" className="py-1 pr-2 text-right font-medium">Posts</th>
              <th scope="col" className="py-1 pr-2 text-right font-medium">Avg post</th>
              {overlay && <th scope="col" className="py-1 pr-2 text-right font-medium">Sentiment σ</th>}
              {overlay && <th scope="col" className="py-1 pr-2 text-right font-medium">{statShort}</th>}
              {overlay && <th scope="col" className="py-1 text-right font-medium">{statShort} σ</th>}
            </tr>
          </thead>
          <tbody>
            {tableRows.map(({ w, s }) => (
              <tr key={w.t} className="border-b border-gray-100 dark:border-gray-800">
                <th scope="row" className="py-1 pr-2 text-left font-normal">{shortDate(w.t)}</th>
                <td className="py-1 pr-2 text-right">{w.n}</td>
                <td className="py-1 pr-2 text-right">{signed(w.mean)}</td>
                {overlay && <td className="py-1 pr-2 text-right">{sg(zs(w.mean))}</td>}
                {overlay && <td className="py-1 pr-2 text-right">{s ? signed(s.v, 1) : "—"}</td>}
                {overlay && <td className="py-1 text-right">{s ? sg(zb(s.v)) : "—"}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
    </>
  );
}

function Line({ dot, label, value, note }: { dot: string; label: string; value: string; note?: string }) {
  return (
    <div className="py-0.5">
      <div className="flex items-center justify-between gap-3">
        <span className="inline-flex items-center gap-1.5 text-gray-600 dark:text-gray-300">
          <span className={`inline-block h-2 w-2 rounded-full ${dot}`} />
          {label}
        </span>
        <span className="font-semibold tabular-nums text-black dark:text-white">{value}</span>
      </div>
      {note && <div className="pl-3.5 text-[11px] text-gray-600 dark:text-gray-400">{note}</div>}
    </div>
  );
}
