"use client";

import { Activity, ArrowDownRight, ArrowUpRight, Globe, Link2, Network, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { BIS_LABEL, BisValue } from "@/components/bis";
import { DonutChart, SimpleBarChart, TimeLineChart } from "@/components/charts";
import {
  EmptyState, ExtLink, KpiCard, MetricDisplay, PageHeader, PriorityBadge, ProvenanceBadge, QUALITY_META, StateView,
} from "@/components/common";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { mergeHistory, QUALITY_CLASSES, sumQuality, sumStats } from "@/lib/aggregate";
import { useAppState, useQuerySuffix } from "@/lib/app-state";
import { useSnapshot } from "@/lib/data";
import { fmtDateTime, fmtDuration, fmtNumber, PRIORITY_ORDER } from "@/lib/utils";

const SOURCE_STATUS: Record<string, "success" | "warning" | "danger" | "outline" | "secondary"> = {
  ok: "success", partial: "warning", error: "danger", not_configured: "outline", never_run: "secondary",
};

export default function OverviewPage() {
  const state = useSnapshot("meta", "websites", "history", "opportunities", "agents");
  const { websiteId } = useAppState();
  const suffix = useQuerySuffix();

  return (
    <>
      <PageHeader
        title="Overview"
        description="Evidence-based backlink intelligence across your monitored websites. Counts are lower bounds from available public and imported data."
      />
      <StateView state={state}>
        {({ meta, websites, history, opportunities, agents }) => {
          const sites = websiteId === "all" ? websites : websites.filter((w) => w.id === websiteId);
          const stats = sumStats(sites);
          const quality = sumQuality(sites);
          const hist = mergeHistory(history, sites.map((s) => s.id));
          const scored = sites.filter((s) => s.bis.score !== null);
          const single = sites.length === 1 ? sites[0] : null;
          const topOpps = opportunities
            .filter((o) => websiteId === "all" || o.website_id === websiteId)
            .sort((a, b) => (PRIORITY_ORDER[a.priority] ?? 9) - (PRIORITY_ORDER[b.priority] ?? 9) || b.relevance - a.relevance)
            .slice(0, 5);
          const latestAgent = [...agents].filter((a) => a.last_run).sort((a, b) => (b.last_run ?? "").localeCompare(a.last_run ?? ""))[0];
          const noData = stats.backlinks === 0;

          return (
            <div className="space-y-6">
              {noData && (
                <EmptyState
                  title={meta.data_mode === "live" ? "No backlinks in the live dataset yet" : "This dataset has no backlinks"}
                  command="bis import gsc ./imports/collabnix-latest-links.csv --website collabnix"
                >
                  Import a Google Search Console “Links” export, an Ahrefs/Moz/Semrush CSV, or run public discovery with{" "}
                  <code className="font-mono">bis run daily</code>. The dashboard never fills gaps with estimated numbers.
                </EmptyState>
              )}

              <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
                <KpiCard label="Monitored websites" value={fmtNumber(sites.length)} icon={<Globe />} />
                <KpiCard label="Known backlinks" value={fmtNumber(stats.backlinks)} icon={<Link2 />} hint="Lower bound" />
                <KpiCard label="Referring domains" value={fmtNumber(stats.referring_domains)} icon={<Network />} />
                <KpiCard
                  label="New (7d)"
                  value={<span className="text-emerald-600 dark:text-emerald-400">+{fmtNumber(stats.new_7d)}</span>}
                  icon={<ArrowUpRight />}
                />
                <KpiCard
                  label="Lost (7d)"
                  value={
                    stats.lost_7d > 0 ? (
                      <span className="text-red-600 dark:text-red-400">−{fmtNumber(stats.lost_7d)}</span>
                    ) : (
                      "0"
                    )
                  }
                  hint={`${fmtNumber(stats.potentially_lost)} potentially lost (re-checking)`}
                  icon={<ArrowDownRight />}
                />
                <KpiCard
                  label="Suspicious indicators"
                  value={fmtNumber(sites.reduce((a, s) => a + s.suspicious_indicators, 0))}
                  icon={<ShieldAlert />}
                  hint={<Link href={`/link-quality/${suffix}`} className="text-primary hover:underline">Review links</Link>}
                />
              </div>

              <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
                <Card>
                  <CardHeader>
                    <CardTitle>{BIS_LABEL}</CardTitle>
                    <CardDescription>Not Moz DA, Ahrefs DR or a Google metric.</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {single ? (
                      <BisValue bis={single.bis} />
                    ) : (
                      <ul className="space-y-2">
                        {sites.map((s) => (
                          <li key={s.id} className="flex items-center justify-between text-sm">
                            <span className="truncate">{s.domain}</span>
                            <span className="shrink-0 whitespace-nowrap tabular-nums">
                              <b>{s.bis.score ?? "—"}</b> <span className="text-xs text-muted-foreground">· conf. {Math.round(s.bis.confidence)}%</span>
                            </span>
                          </li>
                        ))}
                        {scored.length === 0 && <li className="text-xs text-muted-foreground">Insufficient data to compute a score.</li>}
                      </ul>
                    )}
                  </CardContent>
                </Card>

                <Card className="md:col-span-2">
                  <CardHeader>
                    <CardTitle>Third-party authority metrics</CardTitle>
                    <CardDescription>Only shown when a legitimate export was imported.</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Table>
                      <TableHeader>
                        <TableRow className="hover:bg-transparent">
                          <TableHead>Website</TableHead>
                          <TableHead>Moz DA</TableHead>
                          <TableHead>Ahrefs DR</TableHead>
                          <TableHead>Semrush AS</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {sites.map((s) => (
                          <TableRow key={s.id}>
                            <TableCell className="max-w-[160px] truncate text-xs font-medium">{s.domain}</TableCell>
                            <TableCell><MetricDisplay metric="Moz DA" value={s.authority.moz_da} /></TableCell>
                            <TableCell><MetricDisplay metric="Ahrefs DR" value={s.authority.ahrefs_dr} /></TableCell>
                            <TableCell><MetricDisplay metric="Semrush AS" value={s.authority.semrush_as} /></TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Link attributes</CardTitle>
                    <CardDescription>Followed vs nofollow / sponsored / UGC</CardDescription>
                  </CardHeader>
                  <CardContent>
                    {stats.backlinks === 0 ? (
                      <p className="py-10 text-center text-sm text-muted-foreground">No links yet.</p>
                    ) : (
                      <DonutChart
                        data={[
                          { name: "Follow", value: stats.follow, color: "#1D63ED" },
                          { name: "Nofollow", value: stats.nofollow, color: "#94A3B8" },
                          { name: "Sponsored", value: stats.sponsored, color: "#F59E0B" },
                          { name: "UGC", value: stats.ugc, color: "#8B5CF6" },
                        ]}
                      />
                    )}
                  </CardContent>
                </Card>
              </div>

              <div className="grid gap-4 lg:grid-cols-3">
                <Card className="lg:col-span-2">
                  <CardHeader>
                    <CardTitle>Backlink growth history</CardTitle>
                    <CardDescription>Known backlinks and referring domains per day (snapshot history)</CardDescription>
                  </CardHeader>
                  <CardContent>
                    {hist.length === 0 ? (
                      <p className="py-16 text-center text-sm text-muted-foreground">History accumulates after the first daily runs.</p>
                    ) : (
                      <TimeLineChart
                        data={hist as unknown as Record<string, unknown>[]}
                        series={[
                          { key: "backlinks", label: "Backlinks" },
                          { key: "referring_domains", label: "Referring domains" },
                        ]}
                      />
                    )}
                  </CardContent>
                </Card>
                <Card>
                  <CardHeader>
                    <CardTitle>Link quality distribution</CardTitle>
                    <CardDescription>Internal 0–100 quality classification</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <SimpleBarChart
                      layout="vertical"
                      data={QUALITY_CLASSES.map((c) => ({ name: QUALITY_META[c].label, value: quality[c], color: QUALITY_META[c].color }))}
                      valueLabel="Links"
                    />
                  </CardContent>
                </Card>
              </div>

              <div className="grid gap-4 lg:grid-cols-3">
                <Card className="lg:col-span-2">
                  <CardHeader>
                    <CardTitle>Top opportunities</CardTitle>
                    <CardDescription>Legitimate, evidence-backed opportunities. No backlink is guaranteed.</CardDescription>
                  </CardHeader>
                  <CardContent>
                    {topOpps.length === 0 ? (
                      <p className="py-6 text-sm text-muted-foreground">No opportunities discovered yet.</p>
                    ) : (
                      <ul className="divide-y divide-border">
                        {topOpps.map((o) => (
                          <li key={o.id} className="flex items-start justify-between gap-3 py-2.5">
                            <div className="min-w-0">
                              <p className="truncate text-sm font-medium">{o.site_name}</p>
                              <ExtLink href={o.source_url} className="text-xs" />
                            </div>
                            <div className="flex shrink-0 items-center gap-1.5">
                              <Badge variant="outline">{o.category.replace(/_/g, " ")}</Badge>
                              <PriorityBadge value={o.priority} />
                              <ProvenanceBadge value={o.provenance} />
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}
                    <Link href={`/opportunities/${suffix}`} className="mt-2 inline-block text-xs text-primary hover:underline">
                      All opportunities →
                    </Link>
                  </CardContent>
                </Card>
                <Card>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2"><Activity className="size-4 text-primary" /> Latest agent execution</CardTitle>
                  </CardHeader>
                  <CardContent className="text-sm">
                    {latestAgent ? (
                      <dl className="grid grid-cols-2 gap-y-1.5">
                        <dt className="text-muted-foreground">Agent</dt>
                        <dd className="font-medium">{latestAgent.label}</dd>
                        <dt className="text-muted-foreground">Status</dt>
                        <dd><Badge variant={latestAgent.status === "success" ? "success" : latestAgent.status === "error" ? "danger" : "warning"}>{latestAgent.status}</Badge></dd>
                        <dt className="text-muted-foreground">When</dt>
                        <dd>{fmtDateTime(latestAgent.last_run)}</dd>
                        <dt className="text-muted-foreground">Duration</dt>
                        <dd>{fmtDuration(latestAgent.duration_s)}</dd>
                        <dt className="text-muted-foreground">Findings</dt>
                        <dd>{latestAgent.findings}</dd>
                      </dl>
                    ) : (
                      <p className="text-muted-foreground">No agent has run yet.</p>
                    )}
                    <Link href={`/agents/${suffix}`} className="mt-3 inline-block text-xs text-primary hover:underline">
                      Agent activity →
                    </Link>
                  </CardContent>
                </Card>
              </div>

              <Card>
                <CardHeader>
                  <CardTitle>Data freshness &amp; coverage</CardTitle>
                  <CardDescription>
                    {meta.coverage.note} Snapshot generated {fmtDateTime(meta.generated_at)}.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <Table data-testid="sources-table">
                    <TableHeader>
                      <TableRow className="hover:bg-transparent">
                        <TableHead>Source</TableHead>
                        <TableHead>Status</TableHead>
                        <TableHead>Last run</TableHead>
                        <TableHead className="text-right">Records</TableHead>
                        <TableHead>Limitations</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {meta.sources.map((s) => (
                        <TableRow key={s.name}>
                          <TableCell className="font-medium">{s.label}</TableCell>
                          <TableCell><Badge variant={SOURCE_STATUS[s.status] ?? "outline"}>{s.status.replace(/_/g, " ")}</Badge></TableCell>
                          <TableCell className="whitespace-nowrap text-xs">{fmtDateTime(s.last_run)}</TableCell>
                          <TableCell className="text-right tabular-nums">{fmtNumber(s.records)}</TableCell>
                          <TableCell className="text-xs text-muted-foreground">{s.limitations}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {sites.map((s) => (
                      <Badge key={s.id} variant={s.freshness.stale ? "warning" : "success"}>
                        {s.domain}: {s.freshness.stale ? "stale" : "fresh"} · verified {fmtDateTime(s.freshness.last_verification)}
                      </Badge>
                    ))}
                  </div>
                </CardContent>
              </Card>
            </div>
          );
        }}
      </StateView>
    </>
  );
}
