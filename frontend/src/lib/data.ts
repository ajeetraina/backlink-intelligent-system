"use client";

import { useEffect, useState } from "react";
import { useAppState } from "./app-state";
import type {
  AgentRun, AuthorityData, Backlink, CompetitorData, ContentRoadmap, ForensicsData, History, Meta,
  Opportunity, OutreachDraft, OutreachSummary, ReferringDomain, ReportIndexEntry, Website,
} from "./types";

export interface SnapshotFiles {
  meta: Meta;
  websites: Website[];
  backlinks: Backlink[];
  referring_domains: ReferringDomain[];
  history: History;
  authority: AuthorityData;
  competitors: CompetitorData;
  forensics: ForensicsData;
  opportunities: Opportunity[];
  content: ContentRoadmap;
  outreach: OutreachSummary;
  reports: ReportIndexEntry[];
  agents: AgentRun[];
}
export type SnapshotName = keyof SnapshotFiles;

export type LoadState<T> =
  | { status: "loading"; data?: undefined; error?: undefined }
  | { status: "error"; data?: undefined; error: string; httpStatus?: number }
  | { status: "ready"; data: T; error?: undefined };

const cache = new Map<string, Promise<unknown>>();

export class HttpError extends Error {
  constructor(public status: number, url: string) {
    super(`HTTP ${status} for ${url}`);
  }
}

export function fetchJson<T>(url: string, opts: { cache?: boolean } = {}): Promise<T> {
  const useCache = opts.cache !== false;
  if (useCache && cache.has(url)) return cache.get(url) as Promise<T>;
  const p = fetch(url, { credentials: "same-origin" }).then(async (r) => {
    if (!r.ok) throw new HttpError(r.status, url);
    return (await r.json()) as T;
  });
  if (useCache) {
    cache.set(url, p);
    p.catch(() => cache.delete(url));
  }
  return p;
}

/** Load one or more snapshot files for the active dataset mode. */
export function useSnapshot<K extends SnapshotName>(...names: K[]): LoadState<Pick<SnapshotFiles, K>> {
  const { mode, ready } = useAppState();
  const [state, setState] = useState<LoadState<Pick<SnapshotFiles, K>>>({ status: "loading" });
  const key = names.join(",");

  useEffect(() => {
    if (!ready) return;
    let cancelled = false;
    setState({ status: "loading" });
    Promise.all(names.map((n) => fetchJson(`/data/${mode}/${n}.json`)))
      .then((values) => {
        if (cancelled) return;
        const data = Object.fromEntries(names.map((n, i) => [n, values[i]])) as Pick<SnapshotFiles, K>;
        setState({ status: "ready", data });
      })
      .catch((e: unknown) => {
        if (cancelled) return;
        setState({
          status: "error",
          error: e instanceof Error ? e.message : String(e),
          httpStatus: e instanceof HttpError ? e.status : undefined,
        });
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, ready, key]);

  return state;
}

/** Private drafts: only served behind the Cloudflare auth middleware. */
export function usePrivateDrafts(): LoadState<OutreachDraft[]> {
  const { mode, ready } = useAppState();
  const [state, setState] = useState<LoadState<OutreachDraft[]>>({ status: "loading" });
  useEffect(() => {
    if (!ready) return;
    let cancelled = false;
    setState({ status: "loading" });
    fetchJson<OutreachDraft[]>(`/data/private/${mode}/outreach_drafts.json`, { cache: false })
      .then((d) => !cancelled && setState({ status: "ready", data: Array.isArray(d) ? d : [] }))
      .catch((e: unknown) => {
        if (cancelled) return;
        setState({
          status: "error",
          error: e instanceof Error ? e.message : String(e),
          httpStatus: e instanceof HttpError ? e.status : undefined,
        });
      });
    return () => {
      cancelled = true;
    };
  }, [mode, ready]);
  return state;
}

/** Filter helper for the global website selector. */
export function bySite<T extends { website_id: string | null }>(rows: T[], websiteId: string): T[] {
  return websiteId === "all" ? rows : rows.filter((r) => r.website_id === websiteId);
}
