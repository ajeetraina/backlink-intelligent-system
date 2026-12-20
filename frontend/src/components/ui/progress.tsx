import { cn } from "@/lib/utils";

export function Progress({ value, className, tone = "primary" }: { value: number | null; className?: string; tone?: "primary" | "muted" }) {
  const v = Math.max(0, Math.min(100, value ?? 0));
  return (
    <div className={cn("h-1.5 w-full overflow-hidden rounded-full bg-muted", className)}>
      <div className={cn("h-full rounded-full", tone === "primary" ? "bg-primary" : "bg-muted-foreground/40")} style={{ width: `${v}%` }} />
    </div>
  );
}
