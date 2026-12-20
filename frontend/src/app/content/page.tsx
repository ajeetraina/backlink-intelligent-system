"use client";

import { HeartPulse } from "lucide-react";
import { EmptyState, ExtLink, PageHeader, PriorityBadge, ProvenanceBadge, StateView } from "@/components/common";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAppState } from "@/lib/app-state";
import { useSnapshot } from "@/lib/data";
import type { Website } from "@/lib/types";
import { humanize, PRIORITY_ORDER } from "@/lib/utils";

const isHealth = (w: Website) => /health|medical|clinic|pharma/i.test(`${w.category} ${w.name}`);

export default function ContentPage() {
  const state = useSnapshot("content", "websites");
  const { websiteId } = useAppState();
  return (
    <>
      <PageHeader title="Content Recommendations" description="A prioritised roadmap of linkable assets — research, tools, datasets and guides — that can naturally earn editorial links." />
      <StateView state={state}>
        {({ content, websites }) => {
          const sites = websites.filter((w) => (websiteId === "all" || w.id === websiteId) && content[w.id]?.length);
          if (sites.length === 0) return <EmptyState title="No content recommendations yet" command="bis run weekly --only content export" />;
          return (
            <div className="space-y-8">
              {sites.map((w) => (
                <section key={w.id} className="space-y-3">
                  <h2 className="text-sm font-semibold">{w.name} <span className="font-normal text-muted-foreground">· {w.domain}</span></h2>
                  {isHealth(w) && (
                    <div className="flex gap-3 rounded-lg border border-red-500/30 bg-red-500/5 p-4 text-sm" data-testid="medical-safeguards">
                      <HeartPulse className="mt-0.5 size-5 shrink-0 text-red-600" />
                      <div>
                        <p className="font-semibold">Medical content safeguards</p>
                        <ul className="mt-1 list-disc space-y-0.5 pl-4 text-muted-foreground">
                          <li>Cite authoritative medical references (peer-reviewed research, WHO, national health bodies).</li>
                          <li>Have content reviewed by a named, appropriately credentialed expert and disclose the review.</li>
                          <li>Publish editorial policy, review dates and corrections transparently.</li>
                          <li>Never fabricate studies, statistics, expert credentials or endorsements.</li>
                        </ul>
                      </div>
                    </div>
                  )}
                  <div className="grid gap-3 md:grid-cols-2">
                    {[...content[w.id]]
                      .sort((a, b) => (PRIORITY_ORDER[a.priority] ?? 9) - (PRIORITY_ORDER[b.priority] ?? 9))
                      .map((c) => (
                        <Card key={c.id} data-testid="content-card">
                          <CardHeader>
                            <div className="flex flex-wrap items-center gap-1.5">
                              <Badge variant="outline">{humanize(c.asset_type)}</Badge>
                              <PriorityBadge value={c.priority} />
                              <Badge variant="secondary">{c.effort} effort</Badge>
                              <ProvenanceBadge value={c.provenance} />
                            </div>
                            <CardTitle className="pt-1 text-sm">{c.title}</CardTitle>
                            <CardDescription>{c.rationale}</CardDescription>
                          </CardHeader>
                          <CardContent className="space-y-2 text-xs">
                            {c.evidence.length > 0 && (
                              <ul className="space-y-1">
                                {c.evidence.map((e, i) => (
                                  <li key={i} className="text-muted-foreground">
                                    {e.description} {e.url && <ExtLink href={e.url} className="text-[11px]" />}
                                  </li>
                                ))}
                              </ul>
                            )}
                            {c.safeguards.length > 0 && (
                              <div className="rounded-md bg-red-500/5 p-2">
                                <p className="font-semibold text-red-700 dark:text-red-400">Required safeguards</p>
                                <ul className="list-disc pl-4">{c.safeguards.map((s, i) => <li key={i}>{s}</li>)}</ul>
                              </div>
                            )}
                          </CardContent>
                        </Card>
                      ))}
                  </div>
                </section>
              ))}
            </div>
          );
        }}
      </StateView>
    </>
  );
}
