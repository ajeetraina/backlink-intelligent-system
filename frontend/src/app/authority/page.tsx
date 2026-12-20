"use client";

import { AlertTriangle } from "lucide-react";
import { TimeLineChart } from "@/components/charts";
import { ConfidenceBadge, EmptyState, MetricDisplay, PageHeader, SectionNote, StateView } from "@/components/common";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useAppState } from "@/lib/app-state";
import { useSnapshot } from "@/lib/data";
import type { AuthoritySnapshot } from "@/lib/types";
import { fmtDate } from "@/lib/utils";

const METRIC_LABEL: Record<AuthoritySnapshot["metric"], string> = {
  moz_da: "Moz DA",
  ahrefs_dr: "Ahrefs DR",
  semrush_as: "Semrush AS",
  bis: "BIS (internal)",
};
const METRIC_COLOR: Record<AuthoritySnapshot["metric"], string> = { moz_da: "#0EA5A4", ahrefs_dr: "#1D63ED", semrush_as: "#F59E0B", bis: "#8B5CF6" };

function DomainTimeline({ domain, snaps }: { domain: string; snaps: AuthoritySnapshot[] }) {
  const metrics = [...new Set(snaps.map((s) => s.metric))];
  const byDate = new Map<string, Record<string, unknown>>();
  for (const s of snaps) {
    const d = s.as_of.slice(0, 10);
    const row = byDate.get(d) ?? { date: d };
    row[s.metric] = s.value;
    byDate.set(d, row);
  }
  const data = [...byDate.values()].sort((a, b) => String(a.date).localeCompare(String(b.date)));
  return (
    <Card>
      <CardHeader>
        <CardTitle>{domain}</CardTitle>
        <CardDescription>
          {metrics.map((m) => METRIC_LABEL[m]).join(" · ")} — sources: {[...new Set(snaps.map((s) => s.source))].join("; ")}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <TimeLineChart
          data={data}
          yDomain={[0, 100]}
          series={metrics.map((m) => ({ key: m, label: METRIC_LABEL[m], color: METRIC_COLOR[m], dashed: m === "bis" }))}
        />
      </CardContent>
    </Card>
  );
}

export default function AuthorityPage() {
  const state = useSnapshot("authority", "websites");
  const { websiteId } = useAppState();
  return (
    <>
      <PageHeader
        title="Authority Monitor"
        description="Third-party authority metrics from legitimately imported exports, tracked over time and compared with observed referring-domain growth."
      />
      <div className="mb-4">
        <SectionNote>
          The Backlink Intelligence Score (dashed line) is an internal metric and is <b>not</b> Moz DA, Ahrefs DR, Semrush Authority Score or a Google
          ranking signal. Proprietary metrics are never estimated: when no export has been imported they show as “Not available”.
        </SectionNote>
      </div>
      <StateView state={state}>
        {({ authority, websites }) => {
          const sites = websites.filter((w) => websiteId === "all" || w.id === websiteId);
          const snaps = authority.snapshots.filter((s) => websiteId === "all" || s.website_id === websiteId || s.website_id === null);
          const domains = [...new Set(snaps.map((s) => s.domain))];
          return (
            <div className="space-y-6">
              <Card>
                <CardHeader>
                  <CardTitle>Current values</CardTitle>
                  <CardDescription>Latest imported value per metric</CardDescription>
                </CardHeader>
                <CardContent>
                  <Table>
                    <TableHeader>
                      <TableRow className="hover:bg-transparent">
                        <TableHead>Website</TableHead>
                        <TableHead>Moz DA</TableHead>
                        <TableHead>Ahrefs DR</TableHead>
                        <TableHead>Semrush AS</TableHead>
                        <TableHead>BIS (internal)</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {sites.map((s) => (
                        <TableRow key={s.id}>
                          <TableCell className="font-medium">{s.domain}</TableCell>
                          <TableCell><MetricDisplay metric="Moz DA" value={s.authority.moz_da} /></TableCell>
                          <TableCell><MetricDisplay metric="Ahrefs DR" value={s.authority.ahrefs_dr} /></TableCell>
                          <TableCell><MetricDisplay metric="Semrush AS" value={s.authority.semrush_as} /></TableCell>
                          <TableCell className="tabular-nums">
                            {s.bis.score ?? "—"} <span className="text-xs text-muted-foreground">({Math.round(s.bis.confidence)}% conf.)</span>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>

              {authority.alerts.length > 0 && (
                <Card className="border-amber-500/40">
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2"><AlertTriangle className="size-4 text-amber-500" /> Unusual authority changes</CardTitle>
                    <CardDescription>Changes that are not matched by observed referring-domain growth. Review, don&apos;t conclude.</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <ul className="space-y-3">
                      {authority.alerts.map((a, i) => (
                        <li key={i} className="rounded-lg border border-border p-3 text-sm" data-testid="authority-alert">
                          <div className="flex flex-wrap items-center gap-2">
                            <b>{a.domain}</b>
                            <span className="text-muted-foreground">{a.metric}</span>
                            <span className="tabular-nums">{a.from_value} → {a.to_value}</span>
                            <span className="text-xs text-muted-foreground">({fmtDate(a.from_date)} → {fmtDate(a.to_date)})</span>
                            <ConfidenceBadge value={a.confidence} />
                          </div>
                          <p className="mt-1 text-muted-foreground">{a.explanation}</p>
                          {a.referring_domain_change !== null && (
                            <p className="mt-1 text-xs">Observed referring-domain change in the same period: <b>{a.referring_domain_change}</b></p>
                          )}
                        </li>
                      ))}
                    </ul>
                  </CardContent>
                </Card>
              )}

              {domains.length === 0 ? (
                <EmptyState title="No authority history yet" command="bis import metrics ./imports/ahrefs-overview.csv --vendor ahrefs --domain example.com --as-of 2026-12-01">
                  Import Moz, Ahrefs or Semrush exports you are licensed to use. BIS history accumulates automatically after daily runs.
                </EmptyState>
              ) : (
                <div className="grid gap-4 lg:grid-cols-2">
                  {domains.map((d) => <DomainTimeline key={d} domain={d} snaps={snaps.filter((s) => s.domain === d)} />)}
                </div>
              )}
            </div>
          );
        }}
      </StateView>
    </>
  );
}
