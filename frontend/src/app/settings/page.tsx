"use client";

import Link from "next/link";
import { Code, PageHeader, StateView } from "@/components/common";
import { BisBreakdown } from "@/components/bis";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSnapshot } from "@/lib/data";
import { fmtDateTime } from "@/lib/utils";

// Public, non-secret: set NEXT_PUBLIC_REPO_URL (e.g. https://github.com/<org>/<repo>) to link docs.
const REPO_URL = process.env.NEXT_PUBLIC_REPO_URL ?? "";

export default function SettingsPage() {
  const state = useSnapshot("meta", "websites");
  return (
    <>
      <PageHeader
        title="Settings"
        description="Read-only view of the scoring configuration and data sources. Configuration is changed in config/*.yaml or through the authenticated admin API — never from the public dashboard."
        actions={<Button asChild variant="outline" size="sm"><Link href="/admin/login/">Admin sign in</Link></Button>}
      />
      <StateView state={state}>
        {({ meta, websites }) => (
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Backlink Intelligence Score weights</CardTitle>
                <CardDescription>
                  Configured in <Code>config/scoring.yaml</Code>. Missing inputs are excluded and lower the confidence score rather than being guessed.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {websites[0] ? <BisBreakdown bis={websites[0].bis} /> : <p className="text-sm text-muted-foreground">No websites in this snapshot.</p>}
                <p className="mt-3 text-[11px] text-muted-foreground">Values shown for {websites[0]?.domain ?? "—"}. See docs/scoring.md for the full methodology.</p>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Snapshot</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-sm">
                <p>Dataset: <Badge variant={meta.data_mode === "demo" ? "warning" : "success"}>{meta.data_mode}</Badge></p>
                <p>Schema version: {meta.schema_version} · App version: {meta.app_version}</p>
                <p>Generated: {fmtDateTime(meta.generated_at)}</p>
                <p className="text-muted-foreground">{meta.disclaimer}</p>
                <div className="pt-2">
                  <p className="text-xs font-semibold">Documentation</p>
                  <ul className="list-disc pl-5 text-xs">
                    {["architecture.md", "scoring.md", "data-sources.md", "forensics.md", "security.md", "deployment.md"].map((d) => (
                      <li key={d}>
                        {REPO_URL ? (
                          <a className="text-primary hover:underline" href={`${REPO_URL}/blob/main/docs/${d}`} target="_blank" rel="noopener noreferrer">docs/{d}</a>
                        ) : (
                          <Code>docs/{d}</Code>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              </CardContent>
            </Card>
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle>Data sources</CardTitle>
                <CardDescription>Configured in <Code>config/sources.yaml</Code>. All crawling respects robots.txt, rate limits and crawl budgets.</CardDescription>
              </CardHeader>
              <CardContent>
                <Table>
                  <TableHeader>
                    <TableRow className="hover:bg-transparent">
                      <TableHead>Source</TableHead>
                      <TableHead>Status</TableHead>
                      <TableHead>Last run</TableHead>
                      <TableHead>Limitations</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {meta.sources.map((s) => (
                      <TableRow key={s.name}>
                        <TableCell><p className="font-medium">{s.label}</p><p className="font-mono text-[11px] text-muted-foreground">{s.name}</p></TableCell>
                        <TableCell><Badge variant="outline">{s.status.replace(/_/g, " ")}</Badge></TableCell>
                        <TableCell className="text-xs">{fmtDateTime(s.last_run)}</TableCell>
                        <TableCell className="text-xs text-muted-foreground">{s.limitations}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          </div>
        )}
      </StateView>
    </>
  );
}
