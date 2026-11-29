"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { GAP_MEANINGFUL, ordinal, places, sigma } from "./format";
import type { Row } from "./types";

type Props = {
  rows: Row[];
  minPosts: number;
  statLabel: string;
  selected: string | null;
  onPick: (name: string) => void;
};

// Inverse of the standard normal CDF (Acklam's approximation), to turn a rank into σ
function probit(p: number): number {
  const a = [-39.6968302866538, 220.946098424521, -275.928510446969, 138.357751867269, -30.6647980661472, 2.50662827745924];
  const b = [-54.4760987982241, 161.585836858041, -155.698979859887, 66.8013118877197, -13.2806815528857];
  const c = [-0.00778489400243029, -0.322396458041136, -2.40075827716184, -2.54973253934373, 4.37466414146497, 2.93816398269878];
  const d = [0.00778469570904146, 0.32246712907004, 2.445134137143, 3.75440866190742];
  const lo = 0.02425;
  if (p < lo) {
    const q = Math.sqrt(-2 * Math.log(p));
    return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
  }
  if (p > 1 - lo) return -probit(1 - p);
  const q = p - 0.5;
  const r = q * q;
  return ((((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q) /
    (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
}

const lastName = (n: string) => {
  const parts = n.split(" ");
  const last = parts[parts.length - 1];
  return /^(Jr\.|Sr\.|II|III|IV)$/.test(last) ? parts[parts.length - 2] : last;
};

export function TalkVsPlay({ rows, minPosts, statLabel, selected, onPick }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(720);
  const [hover, setHover] = useState<string | null>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(280, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const short = statLabel.replace(/^DARKO /, "");

  // Players with enough posts and games: DPM in σ (as elsewhere on the page),
  // Buzz as its rank turned into σ, since raw Buzz is far too skewed for SDs
  const pts = useMemo(() => {
    const g = rows.filter((r) => r.n >= minPosts && r.statZ != null && r.statGames >= 5 && r.buzzRank != null);
    const n = g.length;
    const byBuzz = [...g].sort((a, b) => b.net - a.net);
    const yOf = new Map(byBuzz.map((r, i) => [r.name, probit((n - i - 0.5) / n)]));
    return g.map((r) => ({ r, x: r.statZ as number, y: yOf.get(r.name) as number }));
  }, [rows, minPosts]);

  const small = W < 500;
  const H = small ? 340 : Math.min(460, Math.round(W * 0.55));
  const M = { l: small ? 50 : 56, r: 16, t: 16, b: small ? 40 : 44 };
  const IW = W - M.l - M.r;
  const IH = H - M.t - M.b;
  const x0 = -3, x1 = 4, y0 = -3, y1 = 3;
  const x = (v: number) => M.l + ((Math.max(x0, Math.min(x1, v)) - x0) / (x1 - x0)) * IW;
  const y = (v: number) => M.t + (1 - (Math.max(y0, Math.min(y1, v)) - y0) / (y1 - y0)) * IH;

  const tone = (gap: number | null) =>
    gap == null ? "e" : gap >= GAP_MEANINGFUL ? "u" : gap <= -GAP_MEANINGFUL ? "o" : "e";

  // Name the extremes, the best players and whoever is selected; skip any label that would collide
  const labels = useMemo(() => {
    const want = new Set<string>();
    const byGap = [...pts].sort((a, b) => (b.r.gap ?? 0) - (a.r.gap ?? 0));
    byGap.slice(0, small ? 3 : 5).forEach((p) => want.add(p.r.name));
    byGap.slice(-(small ? 3 : 5)).forEach((p) => want.add(p.r.name));
    [...pts].sort((a, b) => b.x - a.x).slice(0, small ? 3 : 5).forEach((p) => want.add(p.r.name));
    [...pts].sort((a, b) => b.y - a.y).slice(0, small ? 2 : 4).forEach((p) => want.add(p.r.name));
    const order = [...pts].filter((p) => want.has(p.r.name) || p.r.name === selected)
      .sort((a, b) => (a.r.name === selected ? -1 : b.r.name === selected ? 1 : 0));
    const placed: { x0: number; x1: number; y0: number; y1: number }[] = [];
    const out: { name: string; tx: number; ty: number; anchor: "start" | "end" }[] = [];
    for (const p of order) {
      const text = lastName(p.r.name);
      const w = text.length * 6.4;
      const px = x(p.x), py = y(p.y);
      const right = px + 8 + w < W - M.r;
      const bx0 = right ? px + 7 : px - 7 - w;
      const b = { x0: bx0, x1: bx0 + w, y0: py - 7, y1: py + 7 };
      if (p.r.name !== selected && placed.some((q) => b.x0 < q.x1 && b.x1 > q.x0 && b.y0 < q.y1 && b.y1 > q.y0)) continue;
      placed.push(b);
      out.push({ name: p.r.name, tx: right ? px + 8 : px - 8, ty: py + 4, anchor: right ? "start" : "end" });
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pts, selected, W, H]);

  const hp = pts.find((p) => p.r.name === hover);

  // Best-fit line (least squares): how much talk a player of each level usually gets
  const fit = useMemo(() => {
    const n = pts.length;
    if (n < 3) return null;
    const mx = pts.reduce((a, p) => a + p.x, 0) / n;
    const my = pts.reduce((a, p) => a + p.y, 0) / n;
    const sxy = pts.reduce((a, p) => a + (p.x - mx) * (p.y - my), 0);
    const sxx = pts.reduce((a, p) => a + (p.x - mx) ** 2, 0);
    const syy = pts.reduce((a, p) => a + (p.y - my) ** 2, 0);
    const slope = sxy / sxx;
    return { slope, icpt: my - slope * mx, r: sxy / Math.sqrt(sxx * syy) };
  }, [pts]);
  const fy = (v: number) => (fit ? fit.icpt + fit.slope * v : 0);
  const ticksX = [-2, -1, 0, 1, 2, 3];
  const ticksY = [-2, -1, 0, 1, 2];

  return (
    <div ref={box} className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} className="block h-auto w-full" role="img"
        aria-label={`Each player's ${statLabel} against how much he's talked about. Points below the diagonal play better than they're talked about.`}>
        {/* Shaded halves: below the diagonal = plays better than he's talked about */}
        <polygon className="fill-blue-600/[0.05] dark:fill-blue-400/[0.07]"
          points={`${x(Math.max(x0, y0))},${y(Math.max(x0, y0))} ${x(Math.min(x1, y1))},${y(Math.min(x1, y1))} ${x(x1)},${y(y1)} ${x(x1)},${y(y0)}`} />
        {ticksX.map((v) => (
          <g key={`x${v}`}>
            <line x1={x(v)} x2={x(v)} y1={M.t} y2={M.t + IH}
              className={v === 0 ? "stroke-gray-300 dark:stroke-gray-600" : "stroke-gray-100 dark:stroke-gray-700/60"} />
            <text x={x(v)} y={M.t + IH + 16} textAnchor="middle" fontSize="12" className="fill-gray-500 dark:fill-gray-400">
              {v === 0 ? "avg" : sigma(v).replace(".0", "")}
            </text>
          </g>
        ))}
        {ticksY.map((v) => (
          <g key={`y${v}`}>
            <line x1={M.l} x2={M.l + IW} y1={y(v)} y2={y(v)}
              className={v === 0 ? "stroke-gray-300 dark:stroke-gray-600" : "stroke-gray-100 dark:stroke-gray-700/60"} />
            <text x={M.l - 8} y={y(v) + 4} textAnchor="end" fontSize="12" className="fill-gray-500 dark:fill-gray-400">
              {v === 0 ? "avg" : sigma(v).replace(".0", "")}
            </text>
          </g>
        ))}
        <text x={M.l + IW} y={H - 6} textAnchor="end" fontSize="12" className="fill-gray-600 dark:fill-gray-300">
          Plays better ({short}) →
        </text>
        <text transform={`translate(12 ${M.t}) rotate(-90)`} textAnchor="end" fontSize="12" className="fill-gray-600 dark:fill-gray-300">
          Talked about more (Buzz) →
        </text>

        {/* Talk = play */}
        <line x1={x(Math.max(x0, y0))} y1={y(Math.max(x0, y0))} x2={x(Math.min(x1, y1))} y2={y(Math.min(x1, y1))}
          strokeDasharray="6 4" strokeWidth={1.5} className="stroke-gray-400 dark:stroke-gray-500" />
        <text x={x(2.15)} y={y(2.15) - 8} fontSize="11" textAnchor="end" className="fill-gray-500 dark:fill-gray-400"
          transform={`rotate(${(-Math.atan2(IH / (y1 - y0), IW / (x1 - x0)) * 180) / Math.PI} ${x(2.15)} ${y(2.15) - 8})`}>
          talk matches play
        </text>
        {/* Best fit */}
        {fit && (
          <>
            <line x1={x(x0)} y1={y(fy(x0))} x2={x(x1)} y2={y(fy(x1))} strokeWidth={2}
              className="stroke-violet-600 dark:stroke-violet-400" />
            <text x={x(x1) - 4} y={y(fy(x1)) + 16} fontSize="11" textAnchor="end" className="fill-violet-700 dark:fill-violet-300"
              transform={`rotate(${(-Math.atan2((fit.slope * IH) / (y1 - y0), IW / (x1 - x0)) * 180) / Math.PI} ${x(x1) - 4} ${y(fy(x1)) + 16})`}>
              best fit (r = {fit.r.toFixed(2)})
            </text>
          </>
        )}
        {!small && (
          <>
            <text x={x(3.9)} y={y(-2.75)} textAnchor="end" fontSize="11" className="fill-blue-700 dark:fill-blue-300">Underrated ↘</text>
            <text x={x(-2.9)} y={y(2.75)} fontSize="11" className="fill-orange-700 dark:fill-orange-300">↖ Overrated</text>
          </>
        )}

        {pts.map((p) => {
          const t = tone(p.r.gap);
          const on = p.r.name === selected;
          const cx = x(p.x), cy = y(p.y);
          const cls = t === "u" ? "fill-blue-600 dark:fill-blue-400" : t === "o" ? "fill-orange-500 dark:fill-orange-400" : "fill-gray-400 dark:fill-gray-500";
          const r = on ? 6.5 : t === "e" ? 3.5 : 4.5;
          return (
            <g key={p.r.name}>
              {t === "o"
                ? <rect x={cx - r} y={cy - r} width={r * 2} height={r * 2} transform={`rotate(45 ${cx} ${cy})`} className={`${cls} stroke-white dark:stroke-gray-800`} strokeWidth={1.5} />
                : <circle cx={cx} cy={cy} r={r} className={`${cls} stroke-white dark:stroke-gray-800`} strokeWidth={1.5} />}
              {on && <circle cx={cx} cy={cy} r={r + 3.5} fill="none" strokeWidth={2} className="stroke-gray-900 dark:stroke-white" />}
              {/* Larger invisible target for pointer and touch */}
              <circle cx={cx} cy={cy} r={small ? 10 : 8} fill="transparent" className="cursor-pointer"
                onPointerEnter={() => setHover(p.r.name)} onPointerLeave={() => setHover(null)}
                onClick={() => onPick(p.r.name)} />
            </g>
          );
        })}
        {labels.map((l) => (
          <text key={l.name} x={l.tx} y={l.ty} textAnchor={l.anchor} fontSize="11.5"
            className={`pointer-events-none ${l.name === selected ? "fill-black font-semibold dark:fill-white" : "fill-gray-700 dark:fill-gray-300"}`}>
            {lastName(l.name)}
          </text>
        ))}
      </svg>

      {hp && (
        <div className="pointer-events-none absolute z-10 w-52 rounded-md border border-gray-200 bg-white/95 px-2.5 py-1.5 text-xs shadow-md dark:border-gray-700 dark:bg-gray-800/95"
          style={{ left: Math.max(0, Math.min(W - 212, x(hp.x) + (x(hp.x) > W / 2 ? -220 : 12))), top: Math.max(0, y(hp.y) - 30) }}>
          <div className="mb-0.5 font-semibold text-black dark:text-white">{hp.r.name}</div>
          <div className="text-gray-600 dark:text-gray-300">{ordinal(hp.r.statRank!)} in {short} · {ordinal(hp.r.buzzRank!)} in Buzz</div>
          <div className="text-gray-600 dark:text-gray-300">Gap <span className="font-semibold text-black dark:text-white">{places(hp.r.gap)}</span> · click to open</div>
        </div>
      )}
    </div>
  );
}
