"use client";

import { BisValue } from "@/components/bis";
import { Code, DemoTag, EmptyState, MetricDisplay, PageHeader, SectionNote, StateView } from "@/components/common";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAppState } from "@/lib/app-state";
import { useSnapshot } from "@/lib/data";
import { fmtDateTime, fmtNumber } from "@/lib/utils";

export default function WebsitesPage() {
  const state = useSnapshot("websites");
  const { websiteId } = useAppState();
  return (
    <>
      <PageHeader title="My Websites" description="Each website has independent competitors, keywords, categories, backlink history, reports and opportunities." />
      <div className="mb-4">
        <SectionNote>
          Websites are managed in <Code>config/websites.yaml</Code> or with the admin CLI/API, e.g.{" "}
          <Code>bis website add example.com --name &quot;Example&quot; --category travel_discovery</Code>. No source-code changes are needed.
        </SectionNote>
      </div>
      <StateView state={state}>
        {({ websites }) => {
          const sites = websiteId === "all" ? websites : websites.filter((w) => w.id === websiteId);
          if (sites.length === 0) return <EmptyState title="No websites configured" command="bis website add example.com" />;
          return (
            <div className="grid gap-4 md:grid-cols-2">
              {sites.map((w) => (
                <Card key={w.id} data-testid="website-card">
                  <CardHeader>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <CardTitle className="text-base">{w.name}</CardTitle>
                        <CardDescription>{w.domain} · {w.category}</CardDescription>
                      </div>
                      <div className="flex gap-1">
                        <DemoTag show={w.is_demo} />
                        <Badge variant={w.freshness.stale ? "warning" : "success"}>{w.freshness.stale ? "Stale data" : "Fresh"}</Badge>
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-4 text-sm">
                    {w.description && <p className="text-muted-foreground">{w.description}</p>}
                    <div className="grid grid-cols-3 gap-3">
                      {[
                        ["Backlinks", w.stats.backlinks],
                        ["Ref. domains", w.stats.referring_domains],
                        ["New 7d", w.stats.new_7d],
                        ["Lost 7d", w.stats.lost_7d],
                        ["Follow", w.stats.follow],
                        ["Nofollow", w.stats.nofollow],
                      ].map(([k, v]) => (
                        <div key={k as string} className="rounded-lg bg-muted/60 p-2">
                          <p className="text-[11px] text-muted-foreground">{k}</p>
                          <p className="font-semibold tabular-nums">{fmtNumber(v as number)}</p>
                        </div>
                      ))}
                    </div>
                    <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
                      <div>
                        <p className="text-[11px] text-muted-foreground">Backlink Intelligence Score (internal)</p>
                        <BisValue bis={w.bis} />
                      </div>
                      <div className="flex gap-4 text-xs">
                        <span>Moz DA: <MetricDisplay metric="Moz DA" value={w.authority.moz_da} /></span>
                        <span>Ahrefs DR: <MetricDisplay metric="Ahrefs DR" value={w.authority.ahrefs_dr} /></span>
                        <span>Semrush AS: <MetricDisplay metric="Semrush AS" value={w.authority.semrush_as} /></span>
                      </div>
                    </div>
                    <div>
                      <p className="mb-1 text-[11px] font-medium text-muted-foreground">Competitors</p>
                      <div className="flex flex-wrap gap-1">
                        {w.competitors.length ? w.competitors.map((c) => <Badge key={c} variant="secondary">{c}</Badge>) : <span className="text-xs text-muted-foreground">None configured</span>}
                      </div>
                    </div>
                    <div>
                      <p className="mb-1 text-[11px] font-medium text-muted-foreground">Keywords</p>
                      <div className="flex flex-wrap gap-1">
                        {w.keywords.map((k) => <Badge key={k} variant="outline">{k}</Badge>)}
                      </div>
                    </div>
                    <p className="text-[11px] text-muted-foreground">
                      Last discovery {fmtDateTime(w.freshness.last_discovery)} · last verification {fmtDateTime(w.freshness.last_verification)}
                    </p>
                  </CardContent>
                </Card>
              ))}
            </div>
          );
        }}
      </StateView>
    </>
  );
}
