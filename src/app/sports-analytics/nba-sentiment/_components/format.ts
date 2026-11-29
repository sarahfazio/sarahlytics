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

// Gap is in places (Buzz rank − DPM rank); this many places counts as a real gap
export const GAP_MEANINGFUL = 20;

export const places = (g: number | null) =>
  g == null ? "—" : `${g > 0 ? "+" : g < 0 ? "−" : ""}${Math.abs(g)}`;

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
