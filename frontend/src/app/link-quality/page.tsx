"use client";

import { useMemo } from "react";
import { SimpleBarChart } from "@/components/charts";
import { DataTable, type Column } from "@/components/data-table";
import { EmptyState, ExtLink, KpiCard, PageHeader, QUALITY_META, QualityBadge, SectionNote, StateView } from "@/components/common";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { QUALITY_CLASSES } from "@/lib/aggregate";
import { useAppState } from "@/lib/app-state";
import { bySite, useSnapshot } from "@/lib/data";
import type { Backlink } from "@/lib/types";

const columns: Column<Backlink>[] = [
  { key: "source", header: "Source", cell: (b) => <ExtLink href={b.source_url} className="max-w-[260px]">{b.source_domain}</ExtLink>, sortValue: (b) => b.source_domain },
  { key: "website", header: "Website", cell: (b) => b.website_id, sortValue: (b) => b.website_id },
  { key: "class", header: "Classification", cell: (b) => <QualityBadge value={b.quality_class} score={b.quality_score} />, sortValue: (b) => b.quality_score },
  {
    key: "reasons",
    header: "Explanation",
    cell: (b) => (
      <ul className="list-disc space-y-0.5 pl-4 text-xs text-muted-foreground">
        {b.quality_reasons.map((r, i) => <li key={i}>{r}</li>)}
      </ul>
    ),
  },
];

export default function LinkQualityPage() {
  const state = useSnapshot("backlinks");
  const { websiteId } = useAppState();
  return (
    <>
      <PageHeader title="Link Quality" description="Internal 0–100 quality score per backlink, with an explanation for every classification." />
      <div className="mb-4">
        <SectionNote>
          This platform never submits disavow files or removes links automatically. “Potentially suspicious” means a combination of indicators warrants
          manual review — Google ignores most low-quality links on its own.
        </SectionNote>
      </div>
      <StateView state={state}>
        {({ backlinks }) => <Quality rows={bySite(backlinks, websiteId)} />}
      </StateView>
    </>
  );
}

function Quality({ rows }: { rows: Backlink[] }) {
  const dist = useMemo(() => QUALITY_CLASSES.map((c) => ({ c, n: rows.filter((b) => b.quality_class === c).length })), [rows]);
  const histogram = useMemo(() => {
    const bins = Array.from({ length: 10 }, (_, i) => ({ name: `${i * 10}–${i * 10 + 9}`, value: 0 }));
    for (const b of rows) if (b.quality_score !== null) bins[Math.min(9, Math.floor(b.quality_score / 10))].value += 1;
    return bins;
  }, [rows]);
  const flagged = rows.filter((b) => b.quality_class === "suspicious" || b.quality_class === "low");
  if (rows.length === 0) return <EmptyState title="No links to score yet" command="bis run daily" />;
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
        {dist.map(({ c, n }) => (
          <KpiCard key={c} label={QUALITY_META[c].label} value={<span style={{ color: QUALITY_META[c].color }}>{n}</span>} />
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Distribution by class</CardTitle></CardHeader>
          <CardContent>
            <SimpleBarChart data={dist.map(({ c, n }) => ({ name: QUALITY_META[c].label, value: n, color: QUALITY_META[c].color }))} valueLabel="Links" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Score histogram</CardTitle>
            <CardDescription>Links with insufficient evidence are excluded</CardDescription>
          </CardHeader>
          <CardContent>
            <SimpleBarChart data={histogram.map((b) => ({ ...b, color: "#1D63ED" }))} valueLabel="Links" />
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Low-quality and potentially suspicious links</CardTitle>
          <CardDescription>{flagged.length} links for manual review</CardDescription>
        </CardHeader>
        <DataTable rows={flagged} columns={columns} rowKey={(b) => b.id} initialSort={{ key: "class", dir: "asc" }} testId="flagged-table" />
      </Card>
    </div>
  );
}
