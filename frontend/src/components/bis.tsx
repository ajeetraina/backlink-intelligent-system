"use client";

import { Progress } from "@/components/ui/progress";
import { Tooltip } from "@/components/ui/tooltip";
import type { BisScore } from "@/lib/types";
import { humanize } from "@/lib/utils";

export const BIS_LABEL = "Backlink Intelligence Score (internal)";

export function BisValue({ bis }: { bis: BisScore }) {
  return (
    <Tooltip content="Internal, transparent score computed by this platform. It is not Moz DA, Ahrefs DR, Semrush AS or any Google ranking signal. Confidence = share of weighted inputs that were actually observed.">
      <span tabIndex={0} className="inline-flex cursor-help items-baseline gap-2" data-testid="bis-value">
        <span className="text-2xl font-semibold tabular-nums">{bis.score ?? "—"}</span>
        <span className="text-xs text-muted-foreground">confidence {Math.round(bis.confidence)}%</span>
      </span>
    </Tooltip>
  );
}

export function BisBreakdown({ bis }: { bis: BisScore }) {
  return (
    <div className="space-y-2.5">
      {Object.entries(bis.components).map(([key, c]) => (
        <div key={key}>
          <div className="mb-1 flex items-center justify-between text-xs">
            <span className="font-medium">
              {humanize(key)} <span className="text-muted-foreground">· {Math.round(c.weight * 100)}%</span>
            </span>
            <span className="tabular-nums text-muted-foreground">{c.observed && c.score !== null ? c.score : "not observed"}</span>
          </div>
          <Progress value={c.score} tone={c.observed ? "primary" : "muted"} />
          <p className="mt-0.5 text-[11px] text-muted-foreground">{c.note}</p>
        </div>
      ))}
    </div>
  );
}
