"use client";

import { Check, Minus } from "lucide-react";
import { ConfidenceBadge, EmptyState, ExtLink, PageHeader, PriorityBadge, SectionNote, StateView } from "@/components/common";
import { ExportButton, Toolbar } from "@/components/filters";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useAppState } from "@/lib/app-state";
import { downloadCsv } from "@/lib/csv";
import { useSnapshot } from "@/lib/data";
import type { CompetitorView, GapRow } from "@/lib/types";
import { PRIORITY_ORDER } from "@/lib/utils";

function sortGap(rows: GapRow[]) {
  return [...rows].sort(
    (a, b) => (PRIORITY_ORDER[a.priority] ?? 9) - (PRIORITY_ORDER[b.priority] ?? 9) || b.relevance - a.relevance || b.competitor_count - a.competitor_count,
  );
}

function GapMatrix({ siteId, view }: { siteId: string; view: CompetitorView }) {
  const rows = sortGap(view.gap);
  const cols = view.matrix_domains;
  return (
    <Card data-testid="gap-matrix">
      <CardHeader>
        <CardTitle>{cols[0]}</CardTitle>
        <CardDescription>{rows.length} referring domains link to at least one competitor but not to {cols[0]}</CardDescription>
      </CardHeader>
      <Toolbar>
        <span className="text-xs text-muted-foreground">Sorted by priority, then relevance</span>
        <ExportButton
          disabled={!rows.length}
          onClick={() =>
            downloadCsv(`backlink-gap-${siteId}.csv`, rows, [
              { header: "referring_domain", value: (r) => r.referring_domain },
              ...cols.map((c) => ({ header: `links_to:${c}`, value: (r: GapRow) => (r.links_to[c] ? "yes" : "no") })),
              { header: "competitor_count", value: (r) => r.competitor_count },
              { header: "relevance", value: (r) => r.relevance },
              { header: "evidence_quality", value: (r) => r.evidence_quality },
              { header: "priority", value: (r) => r.priority },
              { header: "evidence_urls", value: (r) => r.evidence_urls },
            ])
          }
        />
      </Toolbar>
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>Referring domain</TableHead>
            {cols.map((c, i) => (
              <TableHead key={c} className={i === 0 ? "bg-primary/5 text-center text-primary" : "text-center"}>
                <span className="inline-block max-w-[120px] truncate" title={c}>{c}</span>
              </TableHead>
            ))}
            <TableHead>Priority</TableHead>
            <TableHead className="text-right">Relevance</TableHead>
            <TableHead>Evidence</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => (
            <TableRow key={r.referring_domain}>
              <TableCell className="font-medium">{r.referring_domain}</TableCell>
              {cols.map((c, i) => (
                <TableCell key={c} className={i === 0 ? "bg-primary/5 text-center" : "text-center"}>
                  {r.links_to[c] ? (
                    <Check className="mx-auto size-4 text-emerald-600" aria-label="links" />
                  ) : (
                    <Minus className="mx-auto size-4 text-muted-foreground/50" aria-label="no link observed" />
                  )}
                </TableCell>
              ))}
              <TableCell><PriorityBadge value={r.priority} /></TableCell>
              <TableCell className="text-right tabular-nums">{r.relevance}</TableCell>
              <TableCell>
                <div className="flex flex-col items-start gap-1">
                  <ConfidenceBadge value={r.evidence_quality} />
                  {r.evidence_urls.slice(0, 2).map((u) => <ExtLink key={u} href={u} className="max-w-[180px] text-xs" />)}
                </div>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Card>
  );
}

export default function BacklinkGapPage() {
  const state = useSnapshot("competitors");
  const { websiteId } = useAppState();
  return (
    <>
      <PageHeader title="Backlink Gap" description="Domains linking to one or more competitors but not (in observed data) to your website. A dash means no link was observed — not that none exists." />
      <div className="mb-4"><SectionNote>Prioritised by topical relevance and evidence quality. Treat every row as a lead to research manually, not a guaranteed link.</SectionNote></div>
      <StateView state={state}>
        {({ competitors }) => {
          const entries = Object.entries(competitors.websites).filter(([id]) => websiteId === "all" || id === websiteId);
          if (entries.every(([, v]) => v.gap.length === 0)) return <EmptyState title="No backlink gap data yet" command="bis import backlinks ./imports/competitor.csv --vendor ahrefs --website <id> --competitor <domain> && bis run weekly --only competitors export" />;
          return <div className="space-y-6">{entries.map(([id, v]) => <GapMatrix key={id} siteId={id} view={v} />)}</div>;
        }}
      </StateView>
    </>
  );
}
