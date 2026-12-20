"use client";

import { AlertTriangle, ExternalLink as ExternalIcon, Info, Loader2, Terminal } from "lucide-react";
import type { ReactNode } from "react";
import { Badge, type BadgeVariant } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Tooltip } from "@/components/ui/tooltip";
import type { LoadState } from "@/lib/data";
import type { Confidence, LinkRel, LinkStatus, MetricValue, Provenance, QualityClass } from "@/lib/types";
import { cn, fmtDate, humanize, safeHref } from "@/lib/utils";

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 max-w-3xl text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

/** Renders loading / error states; children only when data is ready. */
export function StateView<T>({ state, children }: { state: LoadState<T>; children: (data: T) => ReactNode }) {
  if (state.status === "loading") {
    return (
      <div className="flex items-center gap-2 py-16 text-sm text-muted-foreground" role="status">
        <Loader2 className="size-4 animate-spin" /> Loading snapshot…
      </div>
    );
  }
  if (state.status === "error") {
    return (
      <Card className="border-amber-500/40">
        <CardContent className="flex gap-3 p-5 text-sm">
          <AlertTriangle className="mt-0.5 size-5 shrink-0 text-amber-500" />
          <div>
            <p className="font-medium">Snapshot could not be loaded</p>
            <p className="mt-1 text-muted-foreground">
              {state.httpStatus === 404
                ? "No snapshot exists for this dataset yet. Run the engine and export, e.g. "
                : `${state.error}. `}
              {state.httpStatus === 404 && <Code>bis run daily</Code>}
            </p>
          </div>
        </CardContent>
      </Card>
    );
  }
  return <>{children(state.data)}</>;
}

export function EmptyState({ title, children, command }: { title: string; children?: ReactNode; command?: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border px-6 py-12 text-center" data-testid="empty-state">
      <Info className="mb-3 size-6 text-muted-foreground" />
      <p className="font-medium">{title}</p>
      {children && <div className="mt-1 max-w-lg text-sm text-muted-foreground">{children}</div>}
      {command && (
        <pre className="mt-4 flex items-center gap-2 rounded-md bg-muted px-3 py-2 text-left font-mono text-xs">
          <Terminal className="size-3.5 shrink-0" />
          {command}
        </pre>
      )}
    </div>
  );
}

export function Code({ children }: { children: ReactNode }) {
  return <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-[12px]">{children}</code>;
}

export function KpiCard({ label, value, hint, icon, className }: { label: string; value: ReactNode; hint?: ReactNode; icon?: ReactNode; className?: string }) {
  return (
    <Card className={cn("p-4", className)}>
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-medium text-muted-foreground">{label}</p>
        {icon && <span className="text-primary [&_svg]:size-4">{icon}</span>}
      </div>
      <div className="mt-2 text-2xl font-semibold tabular-nums">{value}</div>
      {hint && <div className="mt-1 text-xs text-muted-foreground">{hint}</div>}
    </Card>
  );
}

export function NotAvailable({ metric }: { metric?: string }) {
  return (
    <Tooltip
      content={`${metric ? `${metric}: ` : ""}No legitimate export has been imported for this domain. The platform never estimates or fabricates proprietary metrics. Import a CSV with \`bis import metrics <file> --vendor moz|ahrefs|semrush\`.`}
    >
      <span
        tabIndex={0}
        className="inline-flex cursor-help items-center whitespace-nowrap rounded-full border border-dashed border-border bg-muted/60 px-2 py-0.5 text-[11px] font-medium text-muted-foreground"
        data-testid="not-available"
      >
        Not available
      </span>
    </Tooltip>
  );
}

export function MetricDisplay({ metric, value, large }: { metric: string; value: MetricValue | null | undefined; large?: boolean }) {
  if (!value) return <NotAvailable metric={metric} />;
  return (
    <Tooltip content={`${value.source} · as of ${fmtDate(value.as_of)}`}>
      <span tabIndex={0} className={cn("inline-flex cursor-help items-baseline gap-1 tabular-nums", large ? "text-2xl font-semibold" : "font-medium")}>
        {value.value}
        <span className="text-[10px] font-normal text-muted-foreground">imported</span>
      </span>
    </Tooltip>
  );
}

const PROV: Record<Provenance, { label: string; variant: BadgeVariant }> = {
  observed: { label: "Observed", variant: "success" },
  imported: { label: "Imported", variant: "info" },
  inferred: { label: "Inferred", variant: "warning" },
  ai_generated: { label: "AI-generated", variant: "purple" },
};
export function ProvenanceBadge({ value }: { value: Provenance }) {
  const p = PROV[value] ?? { label: value, variant: "outline" as const };
  return <Badge variant={p.variant}>{p.label}</Badge>;
}

const CONF: Record<Confidence, BadgeVariant> = { high: "success", medium: "warning", low: "outline" };
export function ConfidenceBadge({ value }: { value: Confidence }) {
  return <Badge variant={CONF[value] ?? "outline"}>{humanize(value)} confidence</Badge>;
}

const PRIO: Record<string, BadgeVariant> = { high: "danger", medium: "warning", low: "secondary" };
export function PriorityBadge({ value }: { value: string }) {
  return <Badge variant={PRIO[value] ?? "outline"}>{humanize(value)}</Badge>;
}

export const QUALITY_META: Record<QualityClass, { label: string; variant: BadgeVariant; color: string }> = {
  high: { label: "High quality", variant: "success", color: "#16a34a" },
  moderate: { label: "Moderate", variant: "info", color: "#1D63ED" },
  low: { label: "Low quality", variant: "warning", color: "#f59e0b" },
  suspicious: { label: "Potentially suspicious", variant: "danger", color: "#dc2626" },
  insufficient_evidence: { label: "Insufficient evidence", variant: "outline", color: "#94a3b8" },
};
export function QualityBadge({ value, score }: { value: QualityClass; score?: number | null }) {
  const q = QUALITY_META[value];
  return (
    <Badge variant={q?.variant ?? "outline"}>
      {q?.label ?? value}
      {score !== undefined && score !== null && <span className="tabular-nums opacity-80">· {score}</span>}
    </Badge>
  );
}

const STATUS: Record<LinkStatus, BadgeVariant> = { active: "success", potentially_lost: "warning", lost: "danger", unverified: "outline" };
export function StatusBadge({ value }: { value: LinkStatus }) {
  return <Badge variant={STATUS[value] ?? "outline"}>{humanize(value)}</Badge>;
}

const REL: Record<LinkRel, BadgeVariant> = { follow: "default", nofollow: "secondary", sponsored: "warning", ugc: "purple" };
export function RelBadge({ value }: { value: LinkRel }) {
  return <Badge variant={REL[value] ?? "outline"}>{value}</Badge>;
}

export function DemoTag({ show }: { show: boolean }) {
  return show ? <Badge variant="warning">DEMO</Badge> : null;
}

export function ExtLink({ href, children, className }: { href: string | null | undefined; children?: ReactNode; className?: string }) {
  const safe = safeHref(href);
  if (!safe) return <span className={cn("text-muted-foreground", className)}>{children ?? href ?? "—"}</span>;
  return (
    <a
      href={safe}
      target="_blank"
      rel="noopener noreferrer nofollow"
      className={cn("inline-flex max-w-full items-center gap-1 text-primary hover:underline", className)}
    >
      <span className="truncate">{children ?? safe}</span>
      <ExternalIcon className="size-3 shrink-0" />
    </a>
  );
}

export function SectionNote({ children }: { children: ReactNode }) {
  return (
    <div className="flex gap-2 rounded-lg border border-primary/20 bg-primary/5 p-3 text-xs text-foreground/80">
      <Info className="mt-0.5 size-3.5 shrink-0 text-primary" />
      <div>{children}</div>
    </div>
  );
}
