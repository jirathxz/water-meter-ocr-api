import {
  Area,
  Brush,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Card, CardContent, CardHeader, CardTitle, Skeleton } from "@/components/ui";
import type { SeriesPoint } from "@/lib/api";
import { formatMs } from "@/lib/utils";

export type BrushRange = { sinceMs: number; untilMs: number } | null;

const AXIS = {
  stroke: "hsl(var(--border))",
  tick: { fill: "hsl(var(--muted-foreground))", fontSize: 10 },
};

function clock(ts: number) {
  return new Date(ts).toLocaleTimeString("en-GB", { hour12: false, hour: "2-digit", minute: "2-digit" });
}

function SharedTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  const point = payload[0]?.payload as SeriesPoint | undefined;
  if (!point) return null;
  return (
    <div className="rounded-md border border-border bg-popover px-2 py-1.5 text-[11px] text-popover-foreground shadow-none">
      <div className="num mb-1 text-muted-foreground">{new Date(point.t).toLocaleString("en-GB", { hour12: false })}</div>
      <Row label="requests" value={String(point.requests)} />
      <Row label="5xx" value={String(point.errors)} />
      <Row label="rejections" value={String(point.rejections)} />
      <Row label="p50" value={formatMs(point.p50)} />
      <Row label="p95" value={formatMs(point.p95)} />
      <div className="num mt-1 text-muted-foreground">{label}</div>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-4">
      <span className="text-muted-foreground">{label}</span>
      <span className="num">{value}</span>
    </div>
  );
}

export function TrafficChart({
  points,
  stepSeconds,
  onBrush,
  loading,
}: {
  points: SeriesPoint[];
  stepSeconds: number;
  onBrush: (range: BrushRange) => void;
  loading: boolean;
}) {
  if (loading && points.length === 0) {
    return (
      <Card className="h-full">
        <CardHeader>
          <CardTitle>Traffic and latency</CardTitle>
        </CardHeader>
        <CardContent>
          <Skeleton className="h-48 w-full" />
        </CardContent>
      </Card>
    );
  }

  const data = points.map((point) => ({ ...point, label: clock(point.t) }));
  const stepMs = Math.max(stepSeconds * 1000, 1);

  return (
    <Card className="flex h-full flex-col">
      <CardHeader>
        <CardTitle>Traffic and latency</CardTitle>
        <span className="num text-[11px] text-muted-foreground">drag the brush to filter the table</span>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-1.5">
        <div className="min-h-[150px] w-full flex-1">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data} syncId="telemetry" margin={{ top: 4, right: 8, bottom: 0, left: -18 }}>
              <CartesianGrid strokeDasharray="2 4" stroke={AXIS.stroke} vertical={false} />
              <XAxis dataKey="label" tick={AXIS.tick} tickLine={false} axisLine={{ stroke: AXIS.stroke }} minTickGap={24} />
              <YAxis tick={AXIS.tick} tickLine={false} axisLine={false} width={44} />
              <Tooltip content={<SharedTooltip />} cursor={{ stroke: "hsl(var(--muted-foreground))", strokeDasharray: "3 3" }} />
              <Area
                type="monotone"
                dataKey="requests"
                stroke="hsl(var(--info))"
                fill="hsl(var(--info))"
                fillOpacity={0.12}
                strokeWidth={1.5}
                isAnimationActive={false}
              />
              <Brush
                dataKey="label"
                height={16}
                travellerWidth={6}
                stroke="hsl(var(--border))"
                fill="hsl(var(--muted))"
                onChange={(range: any) => {
                  const { startIndex, endIndex } = range ?? {};
                  if (typeof startIndex !== "number" || typeof endIndex !== "number") {
                    onBrush(null);
                    return;
                  }
                  const start = data[startIndex];
                  const end = data[endIndex];
                  if (!start || !end) {
                    onBrush(null);
                    return;
                  }
                  onBrush({ sinceMs: start.t, untilMs: end.t + stepMs });
                }}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>

        <div className="min-h-[110px] w-full flex-1">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data} syncId="telemetry" margin={{ top: 4, right: 8, bottom: 0, left: -18 }}>
              <CartesianGrid strokeDasharray="2 4" stroke={AXIS.stroke} vertical={false} />
              <XAxis dataKey="label" tick={AXIS.tick} tickLine={false} axisLine={{ stroke: AXIS.stroke }} minTickGap={24} />
              <YAxis tick={AXIS.tick} tickLine={false} axisLine={false} width={44} />
              <Tooltip content={<SharedTooltip />} cursor={{ stroke: "hsl(var(--muted-foreground))", strokeDasharray: "3 3" }} />
              <Line type="monotone" dataKey="p95" stroke="hsl(var(--warn))" strokeWidth={1.5} dot={false} isAnimationActive={false} />
              <Line type="monotone" dataKey="p50" stroke="hsl(var(--muted-foreground))" strokeWidth={1} dot={false} isAnimationActive={false} strokeDasharray="3 3" />
            </ComposedChart>
          </ResponsiveContainer>
        </div>

        <div className="flex items-center gap-4 text-[11px] text-muted-foreground">
          <Legend color="hsl(var(--info))" label="requests" />
          <Legend color="hsl(var(--warn))" label="p95" />
          <Legend color="hsl(var(--muted-foreground))" label="p50" />
        </div>
      </CardContent>
    </Card>
  );
}

function Legend({ color, label }: { color: string; label: string }) {
  return (
    <span className="inline-flex items-center gap-1">
      <span className="inline-block h-[2px] w-3" style={{ background: color }} />
      <span className="num">{label}</span>
    </span>
  );
}