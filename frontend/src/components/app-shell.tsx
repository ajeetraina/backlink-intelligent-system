"use client";

import { AlertTriangle, Menu, Moon, PanelLeftClose, PanelLeftOpen, Sun, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AppStateProvider, useAppState, useQuerySuffix } from "@/lib/app-state";
import { useSnapshot } from "@/lib/data";
import { NAV } from "@/lib/nav";
import { cn } from "@/lib/utils";

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <AppStateProvider>
      <TooltipProvider>
        <Shell>{children}</Shell>
      </TooltipProvider>
    </AppStateProvider>
  );
}

function Logo({ collapsed }: { collapsed: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg viewBox="0 0 32 32" className="size-8 shrink-0" aria-hidden>
        <rect width="32" height="32" rx="8" fill="#1D63ED" />
        <path d="M9 17a4 4 0 0 1 4-4h2v3h-2a1 1 0 0 0 0 2h2v3h-2a4 4 0 0 1-4-4Zm14 0a4 4 0 0 1-4 4h-2v-3h2a1 1 0 0 0 0-2h-2v-3h2a4 4 0 0 1 4 4Z" fill="#fff" />
        <rect x="14" y="15.5" width="4" height="3" rx="1.5" fill="#fff" />
      </svg>
      {!collapsed && (
        <div className="leading-tight">
          <p className="text-sm font-semibold text-white">Backlink Intelligence</p>
          <p className="text-[10px] uppercase tracking-wider text-white/50">Agent · open source</p>
        </div>
      )}
    </div>
  );
}

function Sidebar({ mobileOpen, onClose }: { mobileOpen: boolean; onClose: () => void }) {
  const pathname = usePathname();
  const { sidebarCollapsed: collapsed, toggleSidebar } = useAppState();
  const suffix = useQuerySuffix();
  const norm = (p: string) => (p.endsWith("/") ? p : `${p}/`);

  return (
    <>
      {mobileOpen && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={onClose} />}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex flex-col bg-[#0B214A] text-white transition-all duration-200",
          collapsed ? "lg:w-16" : "lg:w-64",
          mobileOpen ? "w-64 translate-x-0" : "w-64 -translate-x-full lg:translate-x-0",
        )}
        data-testid="sidebar"
      >
        <div className="flex h-14 items-center justify-between px-4">
          <Logo collapsed={collapsed && !mobileOpen} />
          <button className="lg:hidden" onClick={onClose} aria-label="Close menu">
            <X className="size-5" />
          </button>
        </div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto px-2 py-2" aria-label="Main navigation">
          {NAV.map((item) => {
            const active = norm(pathname ?? "/") === norm(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={`${item.href}${suffix}`}
                onClick={onClose}
                title={collapsed ? item.label : undefined}
                className={cn(
                  "flex items-center gap-3 rounded-md px-3 py-2 text-[13px] text-white/70 transition-colors hover:bg-white/10 hover:text-white",
                  active && "bg-[#1D63ED] text-white hover:bg-[#1D63ED]",
                  collapsed && "lg:justify-center lg:px-0",
                )}
                aria-current={active ? "page" : undefined}
              >
                <Icon className="size-4 shrink-0" />
                <span className={cn(collapsed && "lg:hidden")}>{item.label}</span>
              </Link>
            );
          })}
        </nav>
        <button
          onClick={toggleSidebar}
          className="hidden items-center gap-2 border-t border-white/10 px-5 py-3 text-xs text-white/60 hover:text-white lg:flex"
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {collapsed ? <PanelLeftOpen className="size-4" /> : <PanelLeftClose className="size-4" />}
          {!collapsed && "Collapse"}
        </button>
      </aside>
    </>
  );
}

function Topbar({ onMenu }: { onMenu: () => void }) {
  const { mode, setMode, websiteId, setWebsiteId, theme, toggleTheme } = useAppState();
  const sites = useSnapshot("websites");
  const options = [
    { value: "all", label: "All websites" },
    ...(sites.status === "ready" ? sites.data.websites.map((w) => ({ value: w.id, label: w.domain })) : []),
  ];
  if (websiteId !== "all" && !options.some((o) => o.value === websiteId)) options.push({ value: websiteId, label: websiteId });

  return (
    <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-border bg-background/85 px-4 backdrop-blur">
      <Button variant="ghost" size="icon" className="lg:hidden" onClick={onMenu} aria-label="Open menu">
        <Menu />
      </Button>
      <Select label="Website" value={websiteId} onValueChange={setWebsiteId} options={options} className="w-48" data-testid="website-select" />
      <div className="ml-auto flex items-center gap-2">
        <div role="radiogroup" aria-label="Dataset" className="inline-flex h-9 items-center rounded-lg bg-muted p-1 text-xs">
          {(["live", "demo"] as const).map((m) => (
            <button
              key={m}
              role="radio"
              aria-checked={mode === m}
              data-testid={`mode-${m}`}
              onClick={() => setMode(m)}
              className={cn(
                "rounded-md px-3 py-1 font-medium capitalize transition-colors",
                mode === m ? (m === "demo" ? "bg-amber-400 text-black shadow-sm" : "bg-background text-foreground shadow-sm") : "text-muted-foreground hover:text-foreground",
              )}
            >
              {m}
            </button>
          ))}
        </div>
        <Button variant="ghost" size="icon" onClick={toggleTheme} aria-label="Toggle dark mode" data-testid="theme-toggle">
          {theme === "dark" ? <Sun /> : <Moon />}
        </Button>
      </div>
    </header>
  );
}

function DemoBanner() {
  const { mode } = useAppState();
  if (mode !== "demo") return null;
  return (
    <div
      role="alert"
      data-testid="demo-banner"
      className="sticky top-14 z-10 flex items-center justify-center gap-2 bg-amber-300 px-4 py-1.5 text-center text-xs font-semibold text-black"
    >
      <AlertTriangle className="size-3.5" />
      DEMONSTRATION DATA — not real measurements
    </div>
  );
}

function Shell({ children }: { children: ReactNode }) {
  const { sidebarCollapsed } = useAppState();
  const [mobileOpen, setMobileOpen] = useState(false);
  const pathname = usePathname();
  useEffect(() => setMobileOpen(false), [pathname]);

  return (
    <div className="min-h-screen bg-background">
      <Sidebar mobileOpen={mobileOpen} onClose={() => setMobileOpen(false)} />
      <div className={cn("transition-all duration-200", sidebarCollapsed ? "lg:pl-16" : "lg:pl-64")}>
        <Topbar onMenu={() => setMobileOpen(true)} />
        <DemoBanner />
        <main className="mx-auto max-w-[1400px] px-4 py-6 sm:px-6 lg:px-8">{children}</main>
        <footer className="mx-auto max-w-[1400px] px-8 pb-8 text-[11px] text-muted-foreground">
          Backlink Intelligence Agent · Apache-2.0 · Backlink counts are lower bounds from available public and imported data. The
          Backlink Intelligence Score is an internal metric, not Moz DA, Ahrefs DR or a Google ranking signal.
        </footer>
      </div>
    </div>
  );
}
