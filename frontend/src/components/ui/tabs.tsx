"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

interface TabsProps {
  tabs: { value: string; label: React.ReactNode }[];
  value: string;
  onValueChange: (v: string) => void;
  className?: string;
}

export function Tabs({ tabs, value, onValueChange, className }: TabsProps) {
  return (
    <div role="tablist" className={cn("inline-flex h-9 items-center rounded-lg bg-muted p-1 text-muted-foreground", className)}>
      {tabs.map((t) => (
        <button
          key={t.value}
          role="tab"
          aria-selected={value === t.value}
          onClick={() => onValueChange(t.value)}
          className={cn(
            "inline-flex items-center justify-center rounded-md px-3 py-1 text-xs font-medium transition-all",
            value === t.value ? "bg-background text-foreground shadow-sm" : "hover:text-foreground",
          )}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}
