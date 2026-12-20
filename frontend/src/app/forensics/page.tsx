"use client";

import { ShieldAlert } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { SimpleBarChart, TimeLineChart } from "@/components/charts";
import {
  Code, ConfidenceBadge, DemoTag, EmptyState, ExtLink, PageHeader, ProvenanceBadge, SectionNote, StateView,
} from "@/components/common";
import { NetworkGraph } from "@/components/network-graph";
import { Badge, type BadgeVariant } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useAppState } from "@/lib/app-state";
import { useSnapshot } from "@/lib/data";
import type { ForensicFinding, Investigation } from "@/lib/types";
import { cn, fmtDate, fmtDateTime, humanize } from "@/lib/utils";

const ASSESSMENT: Record<Investigation["assessment"], { label: string; variant: BadgeVariant }> = {
  no_significant_indicators: { label: "No significant indicators", variant: "success" },
  some_indicators_review_recommended: { label: "Some indicators — review recommended", variant: "warning" },
  multiple_corroborating_indicators: { label: "Multiple corroborating indicators", variant: "danger" },
  insufficient_evidence: { label: "Insufficient evidence", variant: "outline" },
};
const SEVERITY: Record<ForensicFinding["severity"], BadgeVariant> = { info: "outline", low: "secondary", medium: "warning", high: "danger" };

const DOMAIN_RE = /^(?=.{1,253}$)(?!-)([a-z0-9-]{1,63}(?<!-)\.)+[a-z]{2,63}$/;
function normalizeDomain(input: string): string {
  return input.trim().toLowerCase().replace(/^https?:\/\//, "").replace(/^www\./, "").split(/[/?#]/)[0];
}

function FindingCard({ f }: { f: ForensicFinding }) {
  return (
    <Card data-testid="finding-card">
      <CardHeader>
        <div className="flex flex-wrap items-center gap-2">
          <CardTitle className="text-sm">{f.title}</CardTitle>
          <Badge variant="outline" className="font-mono">{f.signal}</Badge>
          <Badge variant={SEVERITY[f.severity]}>{humanize(f.severity)} severity</Badge>
          <ConfidenceBadge value={f.confidence} />
          <ProvenanceBadge value={f.provenance} />
        </div>
        <CardDescription className="text-sm">{f.description}</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4 text-xs md:grid-cols-3">
        <div>
          <p className="mb-1 font-semibold">Supporting evidence</p>
          <ul className="space-y-1.5">
            {f.evidence.map((e, i) => (
              <li key={i}>
                <span>{e.description}</span>
                {e.url && <ExtLink href={e.url} className="block max-w-full text-[11px]" />}
                {e.observed_at && <span className="block text-[11px] text-muted-foreground">observed {fmtDateTime(e.observed_at)}</span>}
              </li>
            ))}
            {f.evidence.length === 0 && <li className="text-muted-foreground">No evidence recorded (finding should not be trusted).</li>}
          </ul>
        </div>
        <div>
          <p className="mb-1 font-semibold">Alternative explanations</p>
          <ul className="list-disc space-y-1 pl-4 text-muted-foreground">
            {f.alternative_explanations.map((a, i) => <li key={i}>{a}</li>)}
          </ul>
        </div>
        <div>
          <p className="mb-1 font-semibold">Limitations</p>
          <ul className="list-disc space-y-1 pl-4 text-muted-foreground">
            {f.limitations.map((a, i) => <li key={i}>{a}</li>)}
          </ul>
        </div>
      </CardContent>
    </Card>
  );
}

function InvestigationView({ inv }: { inv: Investigation }) {
  const a = ASSESSMENT[inv.assessment] ?? { label: inv.assessment, variant: "outline" as const };
  const authMetrics = [...new Set(inv.timelines.authority.map((p) => p.metric))];
  const authData = useMemo(() => {
    const m = new Map<string, Record<string, unknown>>();
    for (const p of inv.timelines.authority) {
      const row = m.get(p.date) ?? { date: p.date };
      row[p.metric] = p.value;
      m.set(p.date, row);
    }
    return [...m.values()].sort((x, y) => String(x.date).localeCompare(String(y.date)));
  }, [inv]);

  return (
    <div className="space-y-6" data-testid="investigation">
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center gap-2">
            <ShieldAlert className="size-5 text-primary" />
            <CardTitle className="text-base">{inv.subject_domain}</CardTitle>
            <Badge variant={a.variant}>{a.label}</Badge>
            <ConfidenceBadge value={inv.overall_confidence} />
            <DemoTag show={inv.is_demo} />
          </div>
          <CardDescription>Generated {fmtDateTime(inv.generated_at)} · {inv.findings.length} finding(s)</CardDescription>
        </CardHeader>
        <CardContent>
          <p className="text-sm">{inv.summary}</p>
          <p className="mt-2 text-xs text-muted-foreground">
            No domain is classified as manipulative on a single signal. Findings are indicators for human review, each with evidence, alternative explanations
            and limitations.
          </p>
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Authority growth timeline</CardTitle>
            <CardDescription>From imported third-party exports only</CardDescription>
          </CardHeader>
          <CardContent>
            {authData.length ? (
              <TimeLineChart data={authData} series={authMetrics.map((m) => ({ key: m, label: m }))} />
            ) : (
              <p className="py-10 text-center text-sm text-muted-foreground">No authority metrics imported — Not available.</p>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Referring-domain growth timeline</CardTitle>
            <CardDescription>Observed referring domains over time</CardDescription>
          </CardHeader>
          <CardContent>
            {inv.timelines.referring_domains.length ? (
              <TimeLineChart data={inv.timelines.referring_domains as unknown as Record<string, unknown>[]} series={[{ key: "value", label: "Referring domains", color: "#0EA5A4" }]} />
            ) : (
              <p className="py-10 text-center text-sm text-muted-foreground">No history available.</p>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Relationship network</CardTitle>
          <CardDescription>Referring domains, shared infrastructure and other targets. Solid = directly observed; dashed = inferred.</CardDescription>
        </CardHeader>
        <CardContent>
          <NetworkGraph nodes={inv.graph.nodes} edges={inv.graph.edges} />
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Anchor-text distribution</CardTitle>
          </CardHeader>
          <CardContent>
            <SimpleBarChart data={inv.anchor_distribution.map((d) => ({ name: humanize(d.category), value: d.count }))} valueLabel="Anchors" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Domain history</CardTitle>
            <CardDescription>RDAP and Wayback Machine observations</CardDescription>
          </CardHeader>
          <CardContent className="text-sm">
            <dl className="grid grid-cols-2 gap-y-1.5">
              <dt className="text-muted-foreground">Registered</dt><dd>{fmtDate(inv.domain_history.registered)}</dd>
              <dt className="text-muted-foreground">Registrar</dt><dd>{inv.domain_history.registrar ?? "—"}</dd>
              <dt className="text-muted-foreground">First archived</dt><dd>{fmtDate(inv.domain_history.first_archived)}</dd>
              <dt className="text-muted-foreground">Archive captures</dt><dd>{inv.domain_history.archive_captures ?? "—"}</dd>
            </dl>
            {inv.domain_history.archive_gaps.length > 0 && (
              <div className="mt-3">
                <p className="text-xs font-semibold">Archive gaps</p>
                <ul className="text-xs text-muted-foreground">
                  {inv.domain_history.archive_gaps.map((g, i) => <li key={i}>{fmtDate(g.from)} → {fmtDate(g.to)}</li>)}
                </ul>
              </div>
            )}
            {inv.domain_history.notes.map((n, i) => <p key={i} className="mt-2 text-xs text-muted-foreground">{n}</p>)}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Redirect observations</CardTitle>
          </CardHeader>
          <CardContent>
            {inv.redirects.length === 0 ? (
              <p className="text-sm text-muted-foreground">No redirects observed.</p>
            ) : (
              <ul className="space-y-2 text-xs">
                {inv.redirects.map((r, i) => (
                  <li key={i} className="rounded-md bg-muted/60 p-2">
                    <span className="break-all">{r.from_url}</span> <Badge variant="outline">{r.status}</Badge> →{" "}
                    <span className="break-all">{r.to_url}</span>
                    <span className="block text-muted-foreground">{fmtDateTime(r.observed_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Common referring domains</CardTitle>
          <CardDescription>Domains that also link to other investigated targets</CardDescription>
        </CardHeader>
        <CardContent>
          {inv.common_referring_domains.length === 0 ? (
            <p className="text-sm text-muted-foreground">None observed.</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>Referring domain</TableHead>
                  <TableHead>Links to</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {inv.common_referring_domains.map((c) => (
                  <TableRow key={c.domain}>
                    <TableCell className="font-medium">{c.domain}</TableCell>
                    <TableCell><div className="flex flex-wrap gap-1">{c.links_to.map((t) => <Badge key={t} variant="secondary">{t}</Badge>)}</div></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <section className="space-y-3">
        <h2 className="text-sm font-semibold">Findings ({inv.findings.length})</h2>
        {inv.findings.length === 0 ? (
          <p className="text-sm text-muted-foreground">No suspicious-pattern findings were generated from the available data.</p>
        ) : (
          inv.findings.map((f) => <FindingCard key={f.id} f={f} />)
        )}
      </section>

      <Card>
        <CardHeader>
          <CardTitle>Data limitations</CardTitle>
        </CardHeader>
        <CardContent>
          <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground" data-testid="limitations">
            {inv.limitations.map((l, i) => <li key={i}>{l}</li>)}
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}

export default function ForensicsPage() {
  const state = useSnapshot("forensics");
  const { websiteId } = useAppState();
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    const d = new URLSearchParams(window.location.search).get("domain");
    if (d) setQuery(d);
  }, []);

  return (
    <>
      <PageHeader
        title="Backlink Forensics"
        description="Investigate publicly observable backlink profiles for indicators of private blog networks, repurposed expired domains, redirect manipulation and other artificial authority patterns."
      />
      <div className="mb-4">
        <SectionNote>
          Forensic findings are evidence-backed indicators, not verdicts. Legitimate sites can share hosting, have archive gaps or grow quickly after press
          coverage. Only authorised datasets and public sources (Wayback Machine, RDAP, DNS, public HTML) are used.
        </SectionNote>
      </div>
      <StateView state={state}>
        {({ forensics }) => {
          const all = forensics.investigations.filter((i) => websiteId === "all" || i.website_id === websiteId || i.website_id === null);
          const norm = normalizeDomain(query);
          const matches = norm ? all.filter((i) => i.subject_domain.includes(norm)) : all;
          const current = all.find((i) => i.id === selected) ?? (norm && matches.length === 1 ? matches[0] : null) ?? (!norm ? all[0] : null);
          const validDomain = DOMAIN_RE.test(norm);
          return (
            <div className="space-y-6">
              <Card>
                <CardContent className="space-y-3 p-5">
                  <label className="text-xs font-medium" htmlFor="forensic-domain">Investigate a domain</label>
                  <Input
                    id="forensic-domain"
                    placeholder="e.g. example.com"
                    value={query}
                    onChange={(e) => {
                      setQuery(e.target.value);
                      setSelected(null);
                    }}
                    data-testid="forensics-domain-input"
                    className="max-w-md"
                  />
                  {all.length > 0 && (
                    <div className="flex flex-wrap gap-2">
                      {matches.map((i) => (
                        <button
                          key={i.id}
                          onClick={() => setSelected(i.id)}
                          className={cn(
                            "rounded-full border border-border px-3 py-1 text-xs transition-colors hover:bg-accent",
                            current?.id === i.id && "border-primary bg-primary/10 text-primary",
                          )}
                        >
                          {i.subject_domain}
                        </button>
                      ))}
                    </div>
                  )}
                  {norm && matches.length === 0 && (
                    <div className="rounded-lg border border-dashed border-border p-4 text-sm" data-testid="no-investigation">
                      {validDomain ? (
                        <>
                          <p>
                            No investigation exists for <b>{norm}</b> yet. Run one with the engine (it respects robots.txt, rate limits and crawl budgets):
                          </p>
                          <pre className="mt-2 overflow-x-auto rounded-md bg-muted p-3 font-mono text-xs">
{`bis forensics investigate ${norm}
# or via Docker Agent
docker agent run agents/team.yaml --agent forensics --exec "Investigate ${norm} online"`}
                          </pre>
                        </>
                      ) : (
                        <p className="text-muted-foreground">Enter a valid domain name such as <Code>example.com</Code>.</p>
                      )}
                    </div>
                  )}
                </CardContent>
              </Card>
              {all.length === 0 && !norm && (
                <EmptyState title="No investigations yet" command="bis forensics investigate example.com" />
              )}
              {current && <InvestigationView key={current.id} inv={current} />}
            </div>
          );
        }}
      </StateView>
    </>
  );
}
