"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { DataMode } from "./types";

type Theme = "light" | "dark";

interface AppState {
  mode: DataMode;
  setMode: (m: DataMode) => void;
  websiteId: string; // "all" or a website id
  setWebsiteId: (id: string) => void;
  theme: Theme;
  toggleTheme: () => void;
  sidebarCollapsed: boolean;
  toggleSidebar: () => void;
  ready: boolean;
}

const Ctx = createContext<AppState | null>(null);

const LS = { mode: "bis.mode", site: "bis.website", theme: "bis.theme", sidebar: "bis.sidebar" };

function syncQuery(key: string, value: string | null) {
  const url = new URL(window.location.href);
  if (value === null) url.searchParams.delete(key);
  else url.searchParams.set(key, value);
  window.history.replaceState(null, "", url.toString());
}

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [mode, setModeState] = useState<DataMode>("live");
  const [websiteId, setSiteState] = useState("all");
  const [theme, setTheme] = useState<Theme>("light");
  const [sidebarCollapsed, setCollapsed] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    // Query string wins over localStorage so links like ?mode=demo are shareable.
    const q = new URLSearchParams(window.location.search);
    const qMode = q.get("mode");
    const storedMode = localStorage.getItem(LS.mode);
    const m = qMode === "demo" || qMode === "live" ? qMode : storedMode === "demo" ? "demo" : "live";
    setModeState(m);
    setSiteState(q.get("site") ?? localStorage.getItem(LS.site) ?? "all");
    const t = (localStorage.getItem(LS.theme) as Theme | null) ??
      (window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    setTheme(t);
    setCollapsed(localStorage.getItem(LS.sidebar) === "1");
    setReady(true);
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
  }, [theme]);

  const setMode = useCallback((m: DataMode) => {
    setModeState(m);
    localStorage.setItem(LS.mode, m);
    syncQuery("mode", m === "live" ? null : m);
  }, []);
  const setWebsiteId = useCallback((id: string) => {
    setSiteState(id);
    localStorage.setItem(LS.site, id);
    syncQuery("site", id === "all" ? null : id);
  }, []);
  const toggleTheme = useCallback(() => {
    setTheme((t) => {
      const n = t === "dark" ? "light" : "dark";
      localStorage.setItem(LS.theme, n);
      return n;
    });
  }, []);
  const toggleSidebar = useCallback(() => {
    setCollapsed((c) => {
      localStorage.setItem(LS.sidebar, c ? "0" : "1");
      return !c;
    });
  }, []);

  const value = useMemo(
    () => ({ mode, setMode, websiteId, setWebsiteId, theme, toggleTheme, sidebarCollapsed, toggleSidebar, ready }),
    [mode, setMode, websiteId, setWebsiteId, theme, toggleTheme, sidebarCollapsed, toggleSidebar, ready],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAppState(): AppState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAppState must be used inside AppStateProvider");
  return v;
}

/** Preserve mode/site query params on internal navigation links. */
export function useQuerySuffix(): string {
  const { mode, websiteId } = useAppState();
  const p = new URLSearchParams();
  if (mode !== "live") p.set("mode", mode);
  if (websiteId !== "all") p.set("site", websiteId);
  const s = p.toString();
  return s ? `?${s}` : "";
}
