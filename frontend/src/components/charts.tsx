"use client";

import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";

export const SERIES_COLORS = ["#1D63ED", "#0EA5A4", "#F59E0B", "#8B5CF6", "#EF4444", "#64748B"];

export interface LineSeries {
  key: string;
  label: string;
  color?: string;
  dashed?: boolean;
}

export function TimeLineChart({
  data, series, xKey = "date", height = 260, yDomain,
}: {
  data: Record<string, unknown>[];
  series: LineSeries[];
  xKey?: string;
  height?: number;
  yDomain?: [number | "auto", number | "auto"];
}) {
  return (
    <div style={{ height }} className="w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey={xKey} tickLine={false} axisLine={false} minTickGap={24} />
          <YAxis tickLine={false} axisLine={false} domain={yDomain ?? ["auto", "auto"]} allowDecimals={false} />
          <Tooltip />
          {series.length > 1 && <Legend iconType="plainline" wrapperStyle={{ fontSize: 11 }} />}
          {series.map((s, i) => (
            <Line
              key={s.key}
              type="monotone"
              dataKey={s.key}
              name={s.label}
              stroke={s.color ?? SERIES_COLORS[i % SERIES_COLORS.length]}
              strokeWidth={2}
              strokeDasharray={s.dashed ? "5 4" : undefined}
              dot={data.length < 12}
              connectNulls
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function DonutChart({ data, height = 200 }: { data: { name: string; value: number; color: string }[]; height?: number }) {
  const total = data.reduce((a, d) => a + d.value, 0);
  return (
    <div style={{ height }} className="relative w-full">
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie data={data} dataKey="value" nameKey="name" innerRadius="62%" outerRadius="88%" paddingAngle={2} isAnimationActive={false} stroke="none">
            {data.map((d) => (
              <Cell key={d.name} fill={d.color} />
            ))}
          </Pie>
          <Tooltip />
        </PieChart>
      </ResponsiveContainer>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-xl font-semibold tabular-nums">{total}</span>
        <span className="text-[10px] uppercase tracking-wider text-muted-foreground">links</span>
      </div>
    </div>
  );
}

export function SimpleBarChart({
  data, height = 220, layout = "horizontal", valueLabel = "Count",
}: {
  data: { name: string; value: number; color?: string }[];
  height?: number;
  layout?: "horizontal" | "vertical";
  valueLabel?: string;
}) {
  const vertical = layout === "vertical";
  return (
    <div style={{ height }} className="w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout={vertical ? "vertical" : "horizontal"} margin={{ top: 8, right: 12, bottom: 0, left: vertical ? 24 : -12 }}>
          <CartesianGrid strokeDasharray="3 3" horizontal={!vertical} vertical={vertical} />
          {vertical ? (
            <>
              <XAxis type="number" tickLine={false} axisLine={false} allowDecimals={false} />
              <YAxis type="category" dataKey="name" tickLine={false} axisLine={false} width={120} />
            </>
          ) : (
            <>
              <XAxis dataKey="name" tickLine={false} axisLine={false} interval={0} />
              <YAxis tickLine={false} axisLine={false} allowDecimals={false} />
            </>
          )}
          <Tooltip cursor={{ fill: "rgba(29,99,237,0.06)" }} />
          <Bar dataKey="value" name={valueLabel} radius={vertical ? [0, 4, 4, 0] : [4, 4, 0, 0]} isAnimationActive={false}>
            {data.map((d, i) => (
              <Cell key={d.name} fill={d.color ?? SERIES_COLORS[i % SERIES_COLORS.length]} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
