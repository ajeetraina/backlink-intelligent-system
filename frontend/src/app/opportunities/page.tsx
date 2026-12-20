"use client";

import { useMemo, useState } from "react";
import { DataTable, type Column } from "@/components/data-table";
import { DemoTag, EmptyState, ExtLink, PageHeader, PriorityBadge, ProvenanceBadge, SectionNote, StateView } from "@/components/common";
import { ExportButton, opts, Toolbar } from "@/components/filters";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { Tooltip } from "@/components/ui/tooltip";
import { useAppState } from "@/lib/app-state";
import { downloadCsv } from "@/lib/csv";
import { bySite, useSnapshot } from "@/lib/data";
import type { Opportunity } from "@/lib/types";
import { fmtDate, PRIORITY_ORDER } from "@/lib/utils";

const CATEGORIES: Opportunity["category"][] = [
  "broken_link", "unlinked_mention", "resource_page", "guest_article", "education", "open_source_docs", "community", "directory",
  "research_citation", "digital_pr", "podcast_interview", "competitor_gap",
];

const columns: Column<Opportunity>[] = [
  {
    key: "site",
    header: "Website",
    cell: (o) => (
      <div className="min-w-[180px]">
        <p className="flex items-center gap-1.5 font-medium">{o.site_name}<DemoTag show={o.is_demo} /></p>
        <ExtLink href={o.source_url} className="max-w-[220px] text-xs" />
        {o.contact_url ? <ExtLink href={o.contact_url} className="block text-[11px]">Contact page</ExtLink> : <span className="block text-[11px] text-muted-foreground">No contact page found</span>}
      </div>
    ),
    sortValue: (o) => o.site_name,
  },
  { key: "category", header: "Category", cell: (o) => <Badge variant="outline">{o.category.replace(/_/g, " ")}</Badge>, sortValue: (o) => o.category },
  { key: "dest", header: "Suggested destination", cell: (o) => <span className="block max-w-[180px] truncate text-xs">{o.destination_url}</span> },
  { key: "relevance", header: "Relevance", cell: (o) => o.relevance, sortValue: (o) => o.relevance, className: "text-right tabular-nums" },
  { key: "effort", header: "Effort", cell: (o) => o.effort, sortValue: (o) => ({ low: 0, medium: 1, high: 2 })[o.effort] },
  { key: "priority", header: "Priority", cell: (o) => <PriorityBadge value={o.priority} />, sortValue: (o) => PRIORITY_ORDER[o.priority] },
  {
    key: "evidence",
    header: "Evidence",
    cell: (o) => (
      <div className="max-w-[240px] space-y-1 text-xs">
        <div className="flex flex-wrap gap-1">
          <ProvenanceBadge value={o.provenance} />
          {o.validated ? (
            <Badge variant="success">Validated</Badge>
          ) : (
            <Tooltip content={o.validation_notes.join(" · ") || "Not yet validated"}>
              <span tabIndex={0}><Badge variant="warning">Needs validation</Badge></span>
            </Tooltip>
          )}
        </div>
        {o.evidence.map((e, i) => (
          <p key={i} className="text-muted-foreground">
            {e.description}
            {e.url && <ExtLink href={e.url} className="block text-[11px]" />}
          </p>
        ))}
      </div>
    ),
  },
  { key: "next", header: "Next action", cell: (o) => <span className="block max-w-[220px] text-xs">{o.next_action}</span> },
  { key: "status", header: "Status", cell: (o) => <Badge variant="secondary">{o.status.replace(/_/g, " ")}</Badge>, sortValue: (o) => o.status },
  { key: "discovered", header: "Discovered", cell: (o) => fmtDate(o.discovered_at), sortValue: (o) => o.discovered_at, className: "whitespace-nowrap" },
];

export default function OpportunitiesPage() {
  const state = useSnapshot("opportunities");
  const { websiteId } = useAppState();
  const [category, setCategory] = useState("all");
  const [priority, setPriority] = useState("all");
  return (
    <>
      <PageHeader title="Opportunities" description="Legitimate backlink opportunities discovered from public evidence, ranked by relevance, effort and priority." />
      <div className="mb-4">
        <SectionNote>
          <b>No backlink is guaranteed.</b> Each opportunity is a lead for genuine, personalised outreach. Never buy links, use deceptive identities or send bulk
          messages.
        </SectionNote>
      </div>
      <StateView state={state}>
        {({ opportunities }) => {
          const rows = bySite(opportunities, websiteId);
          return <OppTable rows={rows} category={category} setCategory={setCategory} priority={priority} setPriority={setPriority} />;
        }}
      </StateView>
    </>
  );
}

function OppTable(p: { rows: Opportunity[]; category: string; setCategory: (v: string) => void; priority: string; setPriority: (v: string) => void }) {
  const filtered = useMemo(
    () => p.rows.filter((o) => (p.category === "all" || o.category === p.category) && (p.priority === "all" || o.priority === p.priority)),
    [p.rows, p.category, p.priority],
  );
  if (p.rows.length === 0) return <EmptyState title="No opportunities yet" command="bis run daily --only opportunities validate export" />;
  return (
    <Card>
      <Toolbar>
        <Select label="Category" value={p.category} onValueChange={p.setCategory} options={opts(CATEGORIES, "All categories")} data-testid="filter-category" />
        <Select label="Priority" value={p.priority} onValueChange={p.setPriority} options={opts(["high", "medium", "low"], "All priorities")} data-testid="filter-priority" />
        <ExportButton
          disabled={!filtered.length}
          onClick={() =>
            downloadCsv("opportunities.csv", filtered, [
              { header: "id", value: (o) => o.id },
              { header: "website_id", value: (o) => o.website_id },
              { header: "site_name", value: (o) => o.site_name },
              { header: "source_url", value: (o) => o.source_url },
              { header: "contact_url", value: (o) => o.contact_url },
              { header: "category", value: (o) => o.category },
              { header: "destination_url", value: (o) => o.destination_url },
              { header: "relevance", value: (o) => o.relevance },
              { header: "effort", value: (o) => o.effort },
              { header: "priority", value: (o) => o.priority },
              { header: "evidence", value: (o) => o.evidence.map((e) => `${e.description}${e.url ? ` (${e.url})` : ""}`) },
              { header: "next_action", value: (o) => o.next_action },
              { header: "status", value: (o) => o.status },
              { header: "provenance", value: (o) => o.provenance },
              { header: "validated", value: (o) => o.validated },
              { header: "is_demo", value: (o) => o.is_demo },
            ])
          }
        />
      </Toolbar>
      <DataTable rows={filtered} columns={columns} rowKey={(o) => o.id} initialSort={{ key: "priority", dir: "asc" }} testId="opportunities-table" />
    </Card>
  );
}
