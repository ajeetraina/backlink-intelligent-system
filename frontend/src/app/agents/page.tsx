"use client";

import { Fragment, useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import { EmptyState, PageHeader, SectionNote, StateView } from "@/components/common";
import { Badge, type BadgeVariant } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSnapshot } from "@/lib/data";
import type { AgentRun } from "@/lib/types";
import { fmtDateTime, fmtDuration, fmtNumber } from "@/lib/utils";

const STATUS: Record<AgentRun["status"], BadgeVariant> = {
  idle: "outline", running: "info", success: "success", partial: "warning", error: "danger", skipped: "secondary",
};

export default function AgentsPage() {
  const state = useSnapshot("agents");
  const [open, setOpen] = useState<string | null>(null);
  return (
    <>
      <PageHeader title="Agent Activity" description="Execution status of the nine specialised agents, the data sources they accessed, and any LLM usage." />
      <div className="mb-4">
        <SectionNote>
          Model “—” means the step ran on the deterministic Python engine with no LLM inference (zero cost). Token usage and cost are shown only when the
          model provider reports them.
        </SectionNote>
      </div>
      <StateView state={state}>
        {({ agents }) =>
          agents.length === 0 ? (
            <EmptyState title="No agent runs recorded" command="bis run daily" />
          ) : (
            <Card>
              <Table data-testid="agents-table">
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead />
                    <TableHead>Agent</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Last execution</TableHead>
                    <TableHead>Duration</TableHead>
                    <TableHead>Data sources</TableHead>
                    <TableHead className="text-right">Findings</TableHead>
                    <TableHead>Errors</TableHead>
                    <TableHead>Model</TableHead>
                    <TableHead className="text-right">Tokens (in/out)</TableHead>
                    <TableHead className="text-right">Est. cost</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {agents.map((a) => (
                    <Fragment key={a.agent}>
                      <TableRow className="cursor-pointer" onClick={() => setOpen(open === a.agent ? null : a.agent)}>
                        <TableCell className="w-6">{open === a.agent ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}</TableCell>
                        <TableCell>
                          <p className="font-medium">{a.label}</p>
                          <p className="font-mono text-[11px] text-muted-foreground">{a.agent}</p>
                        </TableCell>
                        <TableCell><Badge variant={STATUS[a.status] ?? "outline"}>{a.status}</Badge></TableCell>
                        <TableCell className="whitespace-nowrap text-xs">{fmtDateTime(a.last_run)}</TableCell>
                        <TableCell className="tabular-nums">{fmtDuration(a.duration_s)}</TableCell>
                        <TableCell>
                          <div className="flex max-w-[200px] flex-wrap gap-1">{a.data_sources.map((s) => <Badge key={s} variant="outline">{s}</Badge>)}</div>
                        </TableCell>
                        <TableCell className="text-right tabular-nums">{a.findings}</TableCell>
                        <TableCell className="max-w-[220px] text-xs">
                          {a.errors.length === 0 ? <span className="text-muted-foreground">—</span> : <span className="text-red-600 dark:text-red-400">{a.errors.join("; ")}</span>}
                        </TableCell>
                        <TableCell className="font-mono text-xs">{a.model ?? "—"}</TableCell>
                        <TableCell className="text-right text-xs tabular-nums">{a.tokens ? `${fmtNumber(a.tokens.input)} / ${fmtNumber(a.tokens.output)}` : "—"}</TableCell>
                        <TableCell className="text-right text-xs tabular-nums">{a.estimated_cost_usd !== null ? `$${a.estimated_cost_usd.toFixed(4)}` : "—"}</TableCell>
                      </TableRow>
                      {open === a.agent && (
                        <TableRow className="bg-muted/30 hover:bg-muted/30">
                          <TableCell />
                          <TableCell colSpan={10}>
                            {a.history.length === 0 ? (
                              <p className="text-xs text-muted-foreground">No run history.</p>
                            ) : (
                              <table className="text-xs">
                                <thead>
                                  <tr className="text-muted-foreground"><th className="pr-6 text-left font-medium">Started</th><th className="pr-6 text-left font-medium">Status</th><th className="pr-6 text-left font-medium">Duration</th><th className="text-left font-medium">Findings</th></tr>
                                </thead>
                                <tbody>
                                  {a.history.map((h, i) => (
                                    <tr key={i}><td className="pr-6">{fmtDateTime(h.started_at)}</td><td className="pr-6">{h.status}</td><td className="pr-6">{fmtDuration(h.duration_s)}</td><td>{h.findings}</td></tr>
                                  ))}
                                </tbody>
                              </table>
                            )}
                          </TableCell>
                        </TableRow>
                      )}
                    </Fragment>
                  ))}
                </TableBody>
              </Table>
            </Card>
          )
        }
      </StateView>
    </>
  );
}
