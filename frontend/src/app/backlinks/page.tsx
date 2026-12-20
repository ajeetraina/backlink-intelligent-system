"use client";

import { useMemo, useState } from "react";
import { DataTable, type Column } from "@/components/data-table";
import { EmptyState, ExtLink, PageHeader, ProvenanceBadge, QualityBadge, RelBadge, StateView, StatusBadge } from "@/components/common";
import { ExportButton, opts, SearchInput, Toolbar } from "@/components/filters";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { Tooltip } from "@/components/ui/tooltip";
import { useAppState } from "@/lib/app-state";
import { downloadCsv } from "@/lib/csv";
import { bySite, useSnapshot } from "@/lib/data";
import type { Backlink } from "@/lib/types";
import { fmtDate } from "@/lib/utils";

const columns: Column<Backlink>[] = [
  { key: "source_domain", header: "Source domain", cell: (b) => <span className="font-medium">{b.source_domain}</span>, sortValue: (b) => b.source_domain },
  { key: "source_url", header: "Source URL", cell: (b) => <ExtLink href={b.source_url} className="max-w-[220px]" />, className: "max-w-[240px]" },
  { key: "target_url", header: "Target URL", cell: (b) => <span className="block max-w-[200px] truncate text-xs text-muted-foreground">{b.target_url}</span> },
  { key: "anchor", header: "Anchor text", cell: (b) => <span className="block max-w-[160px] truncate">{b.anchor || <i className="text-muted-foreground">empty</i>}</span>, sortValue: (b) => b.anchor },
  { key: "rel", header: "Attribute", cell: (b) => <RelBadge value={b.rel} />, sortValue: (b) => b.rel },
  { key: "first_seen", header: "First seen", cell: (b) => fmtDate(b.first_seen), sortValue: (b) => b.first_seen, className: "whitespace-nowrap" },
  { key: "last_verified", header: "Last verified", cell: (b) => fmtDate(b.last_verified), sortValue: (b) => b.last_verified, className: "whitespace-nowrap" },
  { key: "status", header: "Status", cell: (b) => <StatusBadge value={b.status} />, sortValue: (b) => b.status },
  {
    key: "quality",
    header: "Quality",
    cell: (b) => (
      <Tooltip content={b.quality_reasons.length ? b.quality_reasons.join(" · ") : "No explanation recorded"}>
        <span tabIndex={0} className="cursor-help"><QualityBadge value={b.quality_class} score={b.quality_score} /></span>
      </Tooltip>
    ),
    sortValue: (b) => b.quality_score,
  },
  {
    key: "evidence",
    header: "Evidence",
    cell: (b) => (
      <span className="flex items-center gap-1">
        <span className="text-xs text-muted-foreground">{b.evidence_source}</span>
        <ProvenanceBadge value={b.provenance} />
      </span>
    ),
    sortValue: (b) => b.evidence_source,
  },
];

export default function BacklinksPage() {
  const state = useSnapshot("backlinks", "websites");
  const { websiteId } = useAppState();
  const [q, setQ] = useState("");
  const [rel, setRel] = useState("all");
  const [status, setStatus] = useState("all");
  const [quality, setQuality] = useState("all");

  return (
    <>
      <PageHeader title="Backlink Explorer" description="Every known backlink with its evidence source. Links are only marked lost after repeated failed verifications — never on a single network error." />
      <StateView state={state}>
        {({ backlinks }) => <Explorer rows={bySite(backlinks, websiteId)} {...{ q, setQ, rel, setRel, status, setStatus, quality, setQuality }} total={backlinks.length} />}
      </StateView>
    </>
  );
}

function Explorer(p: {
  rows: Backlink[]; total: number; q: string; setQ: (v: string) => void; rel: string; setRel: (v: string) => void;
  status: string; setStatus: (v: string) => void; quality: string; setQuality: (v: string) => void;
}) {
  const filtered = useMemo(() => {
    const needle = p.q.trim().toLowerCase();
    return p.rows.filter(
      (b) =>
        (p.rel === "all" || b.rel === p.rel) &&
        (p.status === "all" || b.status === p.status) &&
        (p.quality === "all" || b.quality_class === p.quality) &&
        (!needle || [b.source_domain, b.source_url, b.target_url, b.anchor].some((s) => s.toLowerCase().includes(needle))),
    );
  }, [p.rows, p.q, p.rel, p.status, p.quality]);

  if (p.total === 0) {
    return (
      <EmptyState title="No backlinks yet" command="bis import gsc ./imports/search-console-links.csv --website <id>">
        Import a Search Console links export or run discovery (<code className="font-mono">bis run daily</code>). Public datasets only reveal part of
        any backlink profile.
      </EmptyState>
    );
  }

  return (
    <Card>
      <Toolbar>
        <SearchInput value={p.q} onChange={p.setQ} placeholder="Search domain, URL or anchor…" />
        <Select label="Link attribute" value={p.rel} onValueChange={p.setRel} options={opts(["follow", "nofollow", "sponsored", "ugc"], "All attributes")} data-testid="filter-rel" />
        <Select label="Status" value={p.status} onValueChange={p.setStatus} options={opts(["active", "potentially_lost", "lost", "unverified"], "All statuses")} data-testid="filter-status" />
        <Select
          label="Quality"
          value={p.quality}
          onValueChange={p.setQuality}
          options={opts(["high", "moderate", "low", "suspicious", "insufficient_evidence"], "All quality classes")}
          data-testid="filter-quality"
        />
        <ExportButton
          disabled={filtered.length === 0}
          onClick={() =>
            downloadCsv("backlinks.csv", filtered, [
              { header: "website_id", value: (b) => b.website_id },
              { header: "source_domain", value: (b) => b.source_domain },
              { header: "source_url", value: (b) => b.source_url },
              { header: "target_url", value: (b) => b.target_url },
              { header: "anchor", value: (b) => b.anchor },
              { header: "rel", value: (b) => b.rel },
              { header: "first_seen", value: (b) => b.first_seen },
              { header: "last_seen", value: (b) => b.last_seen },
              { header: "last_verified", value: (b) => b.last_verified },
              { header: "status", value: (b) => b.status },
              { header: "quality_score", value: (b) => b.quality_score },
              { header: "quality_class", value: (b) => b.quality_class },
              { header: "quality_reasons", value: (b) => b.quality_reasons },
              { header: "evidence_source", value: (b) => b.evidence_source },
              { header: "provenance", value: (b) => b.provenance },
              { header: "is_demo", value: (b) => b.is_demo },
            ])
          }
        />
      </Toolbar>
      <DataTable rows={filtered} columns={columns} rowKey={(b) => b.id} initialSort={{ key: "first_seen", dir: "desc" }} testId="backlinks-table" />
    </Card>
  );
}
