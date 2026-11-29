export const signed = (x: number | null | undefined, digits = 2) =>
  x == null || Number.isNaN(x)
    ? "—"
    : (x > 0 ? "+" : x < 0 ? "−" : "") + Math.abs(x).toFixed(digits);

export const sigma = (z: number | null | undefined) => (z == null ? "—" : `${signed(z, 1)}σ`);

export const buzz = (x: number) => {
  const a = Math.abs(x);
  const s = x > 0 ? "+" : x < 0 ? "−" : "";
  return s + (a >= 1000 ? `${(a / 1000).toFixed(1)}k` : a.toFixed(a >= 100 ? 0 : 1));
};

export const ordinal = (n: number) => {
  const s = ["th", "st", "nd", "rd"];
  const v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
};

export const shortDate = (t: number) =>
  new Date(t).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });

// Gap is in σ (DPM σ − Buzz σ); this far from 0 counts as a real gap
export const GAP_MEANINGFUL = 1;

// Inverse of the standard normal CDF (Acklam's approximation)
export function probit(p: number): number {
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

// A Buzz rank (1 = most) among n players, spread onto a bell curve in σ.
// Raw Buzz is far too lopsided for SDs (a few stars are miles ahead), so its
// rank is what gets compared with DPM.
export const rankSigma = (rank: number, n: number) =>
  probit(Math.min(1 - 0.25 / n, Math.max(0.25 / n, (n - rank + 0.5) / n)));

export const gapWord = (g: number | null) =>
  g == null
    ? ""
    : g >= GAP_MEANINGFUL
      ? "plays better than he's talked about"
      : g <= -GAP_MEANINGFUL
        ? "talked about better than he plays"
        : "talk matches play";

export const meanSd = (xs: number[]) => {
  const m = xs.reduce((a, b) => a + b, 0) / xs.length;
  const sd = Math.sqrt(xs.reduce((a, b) => a + (b - m) ** 2, 0) / Math.max(1, xs.length - 1));
  return [m, sd] as const;
};
