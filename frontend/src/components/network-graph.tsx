"use client";

import { forceCenter, forceCollide, forceLink, forceManyBody, forceSimulation, type Simulation, type SimulationLinkDatum, type SimulationNodeDatum } from "d3-force";
import { Maximize2, ZoomIn, ZoomOut } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent, type WheelEvent as ReactWheelEvent } from "react";
import { Button } from "@/components/ui/button";
import type { GraphEdge, GraphNode } from "@/lib/types";

interface SimNode extends SimulationNodeDatum, GraphNode {}
interface SimLink extends SimulationLinkDatum<SimNode> {
  kind: GraphEdge["kind"];
  verified: boolean;
}

const KIND_STYLE: Record<GraphNode["kind"], { fill: string; r: number; label: string }> = {
  subject: { fill: "#1D63ED", r: 14, label: "Investigated domain" },
  referring_domain: { fill: "#0EA5A4", r: 8, label: "Referring domain" },
  competitor: { fill: "#8B5CF6", r: 9, label: "Competitor / other target" },
  ip: { fill: "#64748B", r: 6, label: "IP address" },
  nameserver: { fill: "#F59E0B", r: 6, label: "Nameserver" },
};
const FLAGGED = "#DC2626";
const W = 800;
const H = 480;

export function NetworkGraph({ nodes, edges }: { nodes: GraphNode[]; edges: GraphEdge[] }) {
  const [, setTick] = useState(0);
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  const [hover, setHover] = useState<string | null>(null);
  const simRef = useRef<Simulation<SimNode, SimLink> | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);
  const drag = useRef<{ node?: SimNode; panStart?: { x: number; y: number; vx: number; vy: number } } | null>(null);

  const { simNodes, simLinks } = useMemo(() => {
    const simNodes: SimNode[] = nodes.map((n) => ({ ...n }));
    const ids = new Set(simNodes.map((n) => n.id));
    // Ignore edges that point at unknown nodes rather than crashing on bad data.
    const simLinks: SimLink[] = edges
      .filter((e) => ids.has(e.source) && ids.has(e.target))
      .map((e) => ({ source: e.source, target: e.target, kind: e.kind, verified: e.verified }));
    return { simNodes, simLinks };
  }, [nodes, edges]);

  useEffect(() => {
    const sim = forceSimulation<SimNode>(simNodes)
      .force("link", forceLink<SimNode, SimLink>(simLinks).id((d) => d.id).distance((l) => (l.kind === "links_to" ? 110 : 60)))
      .force("charge", forceManyBody().strength(-260))
      .force("center", forceCenter(W / 2, H / 2))
      .force("collide", forceCollide<SimNode>().radius((d) => KIND_STYLE[d.kind]?.r + 10 || 16))
      .on("tick", () => setTick((t) => t + 1));
    simRef.current = sim;
    return () => {
      sim.stop();
    };
  }, [simNodes, simLinks]);

  const toGraph = (clientX: number, clientY: number) => {
    const svg = svgRef.current;
    if (!svg) return { x: 0, y: 0 };
    const rect = svg.getBoundingClientRect();
    const sx = ((clientX - rect.left) / rect.width) * W;
    const sy = ((clientY - rect.top) / rect.height) * H;
    return { x: (sx - view.x) / view.k, y: (sy - view.y) / view.k };
  };

  const onNodeDown = (e: ReactPointerEvent, n: SimNode) => {
    e.stopPropagation();
    (e.target as Element).setPointerCapture?.(e.pointerId);
    drag.current = { node: n };
    n.fx = n.x;
    n.fy = n.y;
    simRef.current?.alphaTarget(0.3).restart();
  };
  const onBgDown = (e: ReactPointerEvent) => {
    drag.current = { panStart: { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y } };
  };
  const onMove = (e: ReactPointerEvent) => {
    const d = drag.current;
    if (!d) return;
    if (d.node) {
      const p = toGraph(e.clientX, e.clientY);
      d.node.fx = p.x;
      d.node.fy = p.y;
    } else if (d.panStart && svgRef.current) {
      const rect = svgRef.current.getBoundingClientRect();
      const scale = W / rect.width;
      setView((v) => ({ ...v, x: d.panStart!.vx + (e.clientX - d.panStart!.x) * scale, y: d.panStart!.vy + (e.clientY - d.panStart!.y) * scale }));
    }
  };
  const onUp = () => {
    const d = drag.current;
    if (d?.node) {
      d.node.fx = null;
      d.node.fy = null;
      simRef.current?.alphaTarget(0);
    }
    drag.current = null;
  };
  const zoom = (factor: number) =>
    setView((v) => {
      const k = Math.min(4, Math.max(0.3, v.k * factor));
      // zoom around centre
      return { k, x: W / 2 - ((W / 2 - v.x) * k) / v.k, y: H / 2 - ((H / 2 - v.y) * k) / v.k };
    });
  const onWheel = (e: ReactWheelEvent) => {
    if (!e.ctrlKey && !e.metaKey && !e.altKey) return; // don't hijack normal page scroll
    zoom(e.deltaY < 0 ? 1.15 : 1 / 1.15);
  };

  const neighbours = useMemo(() => {
    if (!hover) return null;
    const s = new Set<string>([hover]);
    for (const l of simLinks) {
      const a = typeof l.source === "object" ? (l.source as SimNode).id : String(l.source);
      const b = typeof l.target === "object" ? (l.target as SimNode).id : String(l.target);
      if (a === hover) s.add(b);
      if (b === hover) s.add(a);
    }
    return s;
  }, [hover, simLinks]);

  if (nodes.length === 0) {
    return <p className="py-10 text-center text-sm text-muted-foreground">No relationship data for this investigation.</p>;
  }

  return (
    <div className="relative" data-testid="network-graph">
      <div className="absolute right-2 top-2 z-10 flex gap-1">
        <Button variant="outline" size="icon" onClick={() => zoom(1.2)} aria-label="Zoom in">
          <ZoomIn />
        </Button>
        <Button variant="outline" size="icon" onClick={() => zoom(1 / 1.2)} aria-label="Zoom out">
          <ZoomOut />
        </Button>
        <Button variant="outline" size="icon" onClick={() => setView({ x: 0, y: 0, k: 1 })} aria-label="Reset view">
          <Maximize2 />
        </Button>
      </div>
      <svg
        ref={svgRef}
        viewBox={`0 0 ${W} ${H}`}
        className="h-[420px] w-full cursor-grab touch-none select-none rounded-lg bg-muted/40 active:cursor-grabbing"
        onPointerDown={onBgDown}
        onPointerMove={onMove}
        onPointerUp={onUp}
        onPointerLeave={onUp}
        onWheel={onWheel}
        role="img"
        aria-label="Network graph of referring domains and infrastructure relationships"
      >
        <defs>
          <marker id="arrow" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 0 L 10 5 L 0 10 z" fill="#94a3b8" />
          </marker>
        </defs>
        <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
          {simLinks.map((l, i) => {
            const s = l.source as SimNode;
            const t = l.target as SimNode;
            if (s.x === undefined || t.x === undefined) return null;
            const dim = neighbours && !(neighbours.has(s.id) && neighbours.has(t.id));
            // shorten line so the arrow sits at the node edge
            const dx = t.x! - s.x!;
            const dy = t.y! - s.y!;
            const len = Math.hypot(dx, dy) || 1;
            const rt = (KIND_STYLE[t.kind]?.r ?? 8) + 2;
            return (
              <line
                key={i}
                x1={s.x}
                y1={s.y}
                x2={t.x! - (dx / len) * rt}
                y2={t.y! - (dy / len) * rt}
                stroke={l.verified ? "#64748b" : "#a78bfa"}
                strokeWidth={l.verified ? 1.6 : 1.4}
                strokeDasharray={l.verified ? undefined : "5 4"}
                markerEnd={l.kind === "links_to" || l.kind === "redirects_to" ? "url(#arrow)" : undefined}
                opacity={dim ? 0.15 : 0.85}
                data-verified={l.verified}
              />
            );
          })}
          {simNodes.map((n) => {
            if (n.x === undefined) return null;
            const st = KIND_STYLE[n.kind] ?? KIND_STYLE.referring_domain;
            const dim = neighbours && !neighbours.has(n.id);
            return (
              <g
                key={n.id}
                transform={`translate(${n.x},${n.y})`}
                onPointerDown={(e) => onNodeDown(e, n)}
                onPointerEnter={() => setHover(n.id)}
                onPointerLeave={() => setHover(null)}
                className="cursor-pointer"
                opacity={dim ? 0.25 : 1}
              >
                <circle r={st.r} fill={n.flagged ? FLAGGED : st.fill} stroke={n.flagged ? "#7f1d1d" : "#fff"} strokeWidth={n.flagged ? 2.5 : 1.5} />
                <text y={st.r + 12} textAnchor="middle" className="fill-foreground text-[10px]" style={{ pointerEvents: "none" }}>
                  {n.label.length > 28 ? `${n.label.slice(0, 26)}…` : n.label}
                </text>
                <title>{`${n.label} (${st.label}${n.flagged ? ", flagged" : ""})`}</title>
              </g>
            );
          })}
        </g>
      </svg>
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-[11px] text-muted-foreground" data-testid="graph-legend">
        {Object.entries(KIND_STYLE).map(([k, s]) => (
          <span key={k} className="inline-flex items-center gap-1.5">
            <span className="inline-block size-2.5 rounded-full" style={{ background: s.fill }} />
            {s.label}
          </span>
        ))}
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block size-2.5 rounded-full" style={{ background: FLAGGED }} />
          Flagged by a finding
        </span>
        <span className="inline-flex items-center gap-1.5">
          <svg width="22" height="6"><line x1="0" y1="3" x2="22" y2="3" stroke="#64748b" strokeWidth="2" /></svg>
          Verified (observed)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <svg width="22" height="6"><line x1="0" y1="3" x2="22" y2="3" stroke="#a78bfa" strokeWidth="2" strokeDasharray="5 4" /></svg>
          Inferred
        </span>
        <span>Drag nodes · drag background to pan · Ctrl/⌘ + scroll or buttons to zoom</span>
      </div>
    </div>
  );
}
