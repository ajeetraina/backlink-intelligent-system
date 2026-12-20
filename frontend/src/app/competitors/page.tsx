"use client";

import { EmptyState, ExtLink, PageHeader, SectionNote, StateView } from "@/components/common";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useAppState } from "@/lib/app-state";
import { useSnapshot } from "@/lib/data";

export default function CompetitorsPage() {
  const state = useSnapshot("competitors", "websites");
  const { websiteId } = useAppState();
  return (
    <>
      <PageHeader
        title="Competitor Intelligence"
        description="Configured and suggested competitors, the referring domains observed for them in available data, and the assets that attract their links."
      />
      <div className="mb-4">
        <SectionNote>Competitor profiles are built only from public datasets and your imported exports, so they are partial. Suggested competitors must be confirmed before they are used in gap analysis.</SectionNote>
      </div>
      <StateView state={state}>
        {({ competitors, websites }) => {
          const sites = websites.filter((w) => websiteId === "all" || w.id === websiteId);
          const withData = sites.filter((s) => competitors.websites[s.id]);
          if (withData.length === 0) return <EmptyState title="No competitor analysis yet" command="bis run weekly --only competitors export" />;
          return (
            <div className="space-y-6">
              {withData.map((s) => {
                const view = competitors.websites[s.id];
                return (
                  <section key={s.id} className="space-y-3">
                    <h2 className="text-sm font-semibold">{s.name} <span className="font-normal text-muted-foreground">· {s.domain}</span></h2>
                    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                      {view.competitors.map((c) => (
                        <Card key={c.domain} className="p-4" data-testid="competitor-card">
                          <div className="flex items-start justify-between gap-2">
                            <p className="truncate text-sm font-medium">{c.domain}</p>
                            <Badge variant={c.source === "configured" ? "default" : "warning"}>{c.source}</Badge>
                          </div>
                          <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
                            <div>
                              <dt className="text-muted-foreground">Known ref. domains</dt>
                              <dd className="text-lg font-semibold tabular-nums">{c.known_referring_domains}</dd>
                            </div>
                            <div>
                              <dt className="text-muted-foreground">Shared with {s.domain}</dt>
                              <dd className="text-lg font-semibold tabular-nums">{c.overlap_with_site}</dd>
                            </div>
                          </dl>
                        </Card>
                      ))}
                    </div>
                    <Card>
                      <CardHeader>
                        <CardTitle>Most-linked competitor assets</CardTitle>
                        <CardDescription>Content types that earn editorial links in this niche</CardDescription>
                      </CardHeader>
                      <CardContent>
                        {view.top_assets.length === 0 ? (
                          <p className="text-sm text-muted-foreground">No asset data yet.</p>
                        ) : (
                          <Table>
                            <TableHeader>
                              <TableRow className="hover:bg-transparent">
                                <TableHead>Asset</TableHead>
                                <TableHead>Competitor</TableHead>
                                <TableHead>Type</TableHead>
                                <TableHead className="text-right">Referring domains</TableHead>
                              </TableRow>
                            </TableHeader>
                            <TableBody>
                              {view.top_assets.map((a) => (
                                <TableRow key={a.url}>
                                  <TableCell className="max-w-[320px]"><ExtLink href={a.url} /></TableCell>
                                  <TableCell>{a.competitor}</TableCell>
                                  <TableCell><Badge variant="outline">{a.asset_type.replace(/_/g, " ")}</Badge></TableCell>
                                  <TableCell className="text-right tabular-nums">{a.referring_domains}</TableCell>
                                </TableRow>
                              ))}
                            </TableBody>
                          </Table>
                        )}
                      </CardContent>
                    </Card>
                  </section>
                );
              })}
            </div>
          );
        }}
      </StateView>
    </>
  );
}
