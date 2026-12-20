"use client";

import { useMemo, useState } from "react";
import { DataTable, type Column } from "@/components/data-table";
import { DemoTag, EmptyState, PageHeader, StateView } from "@/components/common";
import { ExportButton, SearchInput, Toolbar } from "@/components/filters";
import { Card } from "@/components/ui/card";
import { useAppState } from "@/lib/app-state";
import { downloadCsv } from "@/lib/csv";
import { bySite, useSnapshot } from "@/lib/data";
import type { ReferringDomain } from "@/lib/types";
import { fmtDate } from "@/lib/utils";

const columns: Column<ReferringDomain>[] = [
  { key: "domain", header: "Domain", cell: (d) => <span className="flex items-center gap-1.5 font-medium">{d.domain}<DemoTag show={d.is_demo} /></span>, sortValue: (d) => d.domain },
  { key: "website", header: "Links to", cell: (d) => d.website_id, sortValue: (d) => d.website_id },
  { key: "backlinks", header: "Backlinks", cell: (d) => d.backlinks, sortValue: (d) => d.backlinks, className: "text-right tabular-nums" },
  { key: "follow", header: "Follow", cell: (d) => d.follow, sortValue: (d) => d.follow, className: "text-right tabular-nums" },
  { key: "avg_quality", header: "Avg quality", cell: (d) => d.avg_quality ?? "—", sortValue: (d) => d.avg_quality, className: "text-right tabular-nums" },
  { key: "topical", header: "Topical relevance", cell: (d) => d.topical_relevance ?? "—", sortValue: (d) => d.topical_relevance, className: "text-right tabular-nums" },
  { key: "first_seen", header: "First seen", cell: (d) => fmtDate(d.first_seen), sortValue: (d) => d.first_seen },
  { key: "last_seen", header: "Last seen", cell: (d) => fmtDate(d.last_seen), sortValue: (d) => d.last_seen },
  { key: "registered", header: "Registered (RDAP)", cell: (d) => fmtDate(d.registered), sortValue: (d) => d.registered },
  { key: "first_archived", header: "First archived (Wayback)", cell: (d) => fmtDate(d.first_archived), sortValue: (d) => d.first_archived },
];

export default function ReferringDomainsPage() {
  const state = useSnapshot("referring_domains");
  const { websiteId } = useAppState();
  const [q, setQ] = useState("");
  return (
    <>
      <PageHeader title="Referring Domains" description="Unique domains linking to your websites, enriched with RDAP registration and Wayback history where available." />
      <StateView state={state}>
        {({ referring_domains }) => {
          const rows = bySite(referring_domains, websiteId);
          return <RefTable rows={rows} q={q} setQ={setQ} />;
        }}
      </StateView>
    </>
  );
}

function RefTable({ rows, q, setQ }: { rows: ReferringDomain[]; q: string; setQ: (v: string) => void }) {
  const filtered = useMemo(() => rows.filter((r) => r.domain.toLowerCase().includes(q.trim().toLowerCase())), [rows, q]);
  if (rows.length === 0) return <EmptyState title="No referring domains yet" command="bis run daily" />;
  return (
    <Card>
      <Toolbar>
        <SearchInput value={q} onChange={setQ} placeholder="Search domains…" />
        <ExportButton
          disabled={!filtered.length}
          onClick={() =>
            downloadCsv("referring-domains.csv", filtered, [
              { header: "website_id", value: (r) => r.website_id },
              { header: "domain", value: (r) => r.domain },
              { header: "backlinks", value: (r) => r.backlinks },
              { header: "follow", value: (r) => r.follow },
              { header: "avg_quality", value: (r) => r.avg_quality },
              { header: "topical_relevance", value: (r) => r.topical_relevance },
              { header: "first_seen", value: (r) => r.first_seen },
              { header: "last_seen", value: (r) => r.last_seen },
              { header: "registered", value: (r) => r.registered },
              { header: "first_archived", value: (r) => r.first_archived },
              { header: "is_demo", value: (r) => r.is_demo },
            ])
          }
        />
      </Toolbar>
      <DataTable rows={filtered} columns={columns} rowKey={(r) => `${r.website_id}:${r.domain}`} initialSort={{ key: "backlinks", dir: "desc" }} />
    </Card>
  );
}
