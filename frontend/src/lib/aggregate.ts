import type { History, HistoryPoint, QualityClass, Website } from "./types";

export const QUALITY_CLASSES: QualityClass[] = ["high", "moderate", "low", "suspicious", "insufficient_evidence"];

export function sumStats(sites: Website[]) {
  const z = { backlinks: 0, referring_domains: 0, new_7d: 0, lost_7d: 0, potentially_lost: 0, follow: 0, nofollow: 0, sponsored: 0, ugc: 0 };
  for (const s of sites) for (const k of Object.keys(z) as (keyof typeof z)[]) z[k] += s.stats[k] ?? 0;
  return z;
}

export function sumQuality(sites: Website[]): Record<QualityClass, number> {
  const z = Object.fromEntries(QUALITY_CLASSES.map((c) => [c, 0])) as Record<QualityClass, number>;
  for (const s of sites) for (const c of QUALITY_CLASSES) z[c] += s.quality_distribution?.[c] ?? 0;
  return z;
}

/** Merge per-site history into one series by date (sums; BIS averaged over sites that have it). */
export function mergeHistory(history: History, siteIds: string[]): HistoryPoint[] {
  const byDate = new Map<string, HistoryPoint & { bisN: number; bisSum: number }>();
  for (const id of siteIds) {
    for (const p of history[id] ?? []) {
      const cur = byDate.get(p.date) ?? { date: p.date, backlinks: 0, referring_domains: 0, new: 0, lost: 0, bis: null, bisN: 0, bisSum: 0 };
      cur.backlinks += p.backlinks;
      cur.referring_domains += p.referring_domains;
      cur.new += p.new;
      cur.lost += p.lost;
      if (p.bis !== null) {
        cur.bisN += 1;
        cur.bisSum += p.bis;
      }
      byDate.set(p.date, cur);
    }
  }
  return [...byDate.values()]
    .sort((a, b) => a.date.localeCompare(b.date))
    .map(({ bisN, bisSum, ...p }) => ({ ...p, bis: bisN ? Math.round(bisSum / bisN) : null }));
}
