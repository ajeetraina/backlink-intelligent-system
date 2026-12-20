"use client";

import { Lock, MailCheck } from "lucide-react";
import Link from "next/link";
import { Code, KpiCard, PageHeader, ProvenanceBadge, SectionNote, StateView } from "@/components/common";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAppState } from "@/lib/app-state";
import { bySite, usePrivateDrafts, useSnapshot } from "@/lib/data";
import { fmtDateTime } from "@/lib/utils";

function Drafts() {
  const drafts = usePrivateDrafts();
  const { websiteId } = useAppState();
  if (drafts.status === "loading") return <p className="text-sm text-muted-foreground">Loading drafts…</p>;
  if (drafts.status === "error") {
    return (
      <Card data-testid="drafts-locked">
        <CardContent className="flex gap-3 p-5 text-sm">
          <Lock className="mt-0.5 size-5 shrink-0 text-primary" />
          <div>
            <p className="font-medium">Outreach drafts are private</p>
            <p className="mt-1 text-muted-foreground">
              {drafts.httpStatus === 401 || drafts.httpStatus === 403 ? "You are not signed in. " : "No private drafts were published with this deployment. "}
              <Link href="/admin/login/" className="text-primary hover:underline">Sign in at /admin/login</Link> to view drafts on a deployment built with{" "}
              <Code>INCLUDE_PRIVATE=1</Code>, or review them locally with <Code>bis outreach list</Code>.
            </p>
          </div>
        </CardContent>
      </Card>
    );
  }
  const rows = bySite(drafts.data, websiteId);
  if (rows.length === 0) return <p className="text-sm text-muted-foreground">No drafts.</p>;
  return (
    <div className="space-y-3">
      {rows.map((d) => (
        <Card key={d.id} data-testid="draft-card">
          <CardHeader>
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge variant="outline">{d.template.replace(/_/g, " ")}</Badge>
              <Badge variant={d.status === "approved" ? "success" : d.status === "rejected" ? "danger" : "warning"}>{d.status.replace(/_/g, " ")}</Badge>
              <ProvenanceBadge value={d.provenance} />
              <span className="text-xs text-muted-foreground">{d.website_id} · {fmtDateTime(d.created_at)}</span>
            </div>
            <CardTitle className="pt-1 text-sm">{d.subject}</CardTitle>
          </CardHeader>
          <CardContent>
            <pre className="whitespace-pre-wrap rounded-md bg-muted/60 p-3 font-sans text-sm">{d.body}</pre>
            <p className="mt-2 text-xs text-muted-foreground">
              Review, personalise and verify facts before use. Approve with <Code>bis outreach approve {d.id}</Code> or reject with{" "}
              <Code>bis outreach reject {d.id}</Code>. Approved drafts are sent manually by a person — never automatically.
            </p>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

export default function OutreachPage() {
  const state = useSnapshot("outreach");
  return (
    <>
      <PageHeader title="Outreach" description="Personalised outreach drafts generated from verified opportunities. Every draft requires administrator approval." />
      <div className="mb-4">
        <SectionNote>
          <b>Nothing is ever sent automatically.</b> No bulk messaging, no deceptive identities, no automated account creation. Drafts marked AI-generated must be
          reviewed and edited by a person.
        </SectionNote>
      </div>
      <StateView state={state}>
        {({ outreach }) => (
          <div className="space-y-6">
            <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
              <KpiCard label="Drafts awaiting review" value={outreach.drafts} icon={<MailCheck />} />
              <KpiCard label="Approved" value={outreach.approved} />
              <KpiCard label="Rejected" value={outreach.rejected} />
              <KpiCard label="Sent manually" value={outreach.sent_manually} />
            </div>
            {outreach.note && <p className="text-xs text-muted-foreground">{outreach.note}</p>}
            <Card>
              <CardHeader>
                <CardTitle>Drafts</CardTitle>
                <CardDescription>Private — loaded only for signed-in administrators</CardDescription>
              </CardHeader>
              <CardContent>
                <Drafts />
              </CardContent>
            </Card>
          </div>
        )}
      </StateView>
    </>
  );
}
