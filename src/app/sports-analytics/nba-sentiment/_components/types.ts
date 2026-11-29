// Shape of public/data/nba-sentiment.json, written by
// nba-web-scraping/analyze.py → export_site_data().

export type Week = { t: number; mean: number | null; se: number; n: number };

export type PlayerVariant = {
  mean: number | null; // adjusted (shrunk toward the average for small samples)
  raw_mean: number | null;
  sd: number;
  ess: number | null;
  net: number; // Buzz: score × weight, summed
  pos_pct: number;
  neg_pct: number;
  weeks: Week[];
};

export type StatSeries = {
  series: { t: number; v: number; g: number }[];
  last: number | null;
  games: number;
};

export type Player = {
  name: string;
  n: number;
  upvotes: number;
  v: Record<string, PlayerVariant>;
  stats: Record<string, StatSeries>;
};

export type Post = {
  p: string;
  s: number;
  u: number;
  t: number;
  url: string;
  title: string;
  why?: string;
};

export type VariantMeta = {
  overall: { t: number; mean: number | null }[];
  overall_mean: number;
  ref_mu: number;
  ref_sd: number;
  ref_n: number;
};

export type StatMeta = {
  key: string;
  label: string;
  source: string;
  mu: number;
  sd: number;
  n: number;
  as_of: string;
};

export type SentimentData = {
  run: string;
  span: string;
  n_posts: number;
  method: string;
  min_n: number;
  min_posts: number;
  t0: number;
  t1: number;
  season_start: number | null;
  weighting: string;
  variants: Record<string, VariantMeta>;
  featured: string[];
  stats: StatMeta[];
  players: Player[];
  posts: Post[];
  posts_note?: string;
};

// One player as shown, for the chosen average and stat
export type Row = {
  name: string;
  n: number;
  mean: number | null;
  raw: number | null;
  net: number;
  z: number | null;
  posPct: number;
  negPct: number;
  weeks: Week[];
  stat: StatSeries | null;
  statLast: number | null;
  statGames: number;
  statZ: number | null;
  // Ranks among players with enough posts (1 = best), and Buzz rank in σ;
  // gap = statZ − buzzZ
  buzzRank: number | null;
  statRank: number | null;
  buzzZ: number | null;
  gap: number | null;
};
