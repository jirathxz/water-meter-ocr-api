import { RotateCcw } from "lucide-react";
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

import { Button, Card, CardContent, CardHeader, CardTitle, Skeleton } from "@/components/ui";
import type { SeriesPoint } from "@/lib/api";
import { formatMs } from "@/lib/utils";

export type BrushRange = { sinceMs: number; untilMs: number } | null;

const AXIS = {
  stroke: "hsl(var(--border) / 0.45)",
  tick: { fill: "hsl(var(--muted-foreground))", fontSize: 10 },
};

function formatYAxis(value: number) {
  if (value >= 1000) {
    const scaled = value / 1000;
    return `${Number.isInteger(scaled) ? scaled.toFixed(0) : scaled.toFixed(1)}k`;
  }
  return String(value);
}

function clock(ts: number) {
  return new Date(ts).toLocaleTimeString("en-GB", { hour12: false, hour: "2-digit", minute: "2-digit" });
}

function SharedTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  const point = payload[0]?.payload as SeriesPoint | undefined;
  if (!point) return null;
  return (
    <div className="rounded-lg bg-popover px-2.5 py-2 text-2xs text-popover-foreground shadow-xl">
      <div className="num mb-1 text-muted-foreground">{new Date(point.t).toLocaleString("en-GB", { hour12: false })}</div>
      <Row label="คำขอ" value={String(point.requests)} />
      <Row label="5xx" value={String(point.errors)} />
      <Row label="ปฏิเสธภาพ" value={String(point.rejections)} />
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
  brushed = false,
  loading,
}: {
  points: SeriesPoint[];
  stepSeconds: number;
  onBrush: (range: BrushRange) => void;
  brushed?: boolean;
  loading: boolean;
}) {
  if (loading && points.length === 0) {
    return (
      <Card className="h-full">
        <CardHeader>
          <CardTitle>ปริมาณคำขอและความหน่วง OCR</CardTitle>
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
        <CardTitle>ปริมาณคำขอและความหน่วง OCR</CardTitle>
        <div className="flex items-center gap-2">
          {brushed ? (
            <Button variant="ghost" size="sm" className="h-6 px-2 text-2xs" onClick={() => onBrush(null)}>
              <RotateCcw className="h-3 w-3" />
              รีเซ็ตการซูม
            </Button>
          ) : (
            <span className="num text-2xs text-muted-foreground">ลากแถบเพื่อซูม</span>
          )}
        </div>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-1.5">
        <div className="min-h-[150px] w-full flex-1">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data} syncId="telemetry" margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="2 4" stroke={AXIS.stroke} vertical={false} />
              <XAxis dataKey="label" tick={AXIS.tick} tickLine={false} axisLine={{ stroke: AXIS.stroke }} minTickGap={24} />
              <YAxis tick={AXIS.tick} tickFormatter={formatYAxis} tickLine={false} axisLine={false} width={52} />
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
                height={14}
                travellerWidth={4}
                stroke="hsl(var(--muted-foreground) / 0.25)"
                fill="transparent"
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
            <ComposedChart data={data} syncId="telemetry" margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="2 4" stroke={AXIS.stroke} vertical={false} />
              <XAxis dataKey="label" tick={AXIS.tick} tickLine={false} axisLine={{ stroke: AXIS.stroke }} minTickGap={24} />
              <YAxis tick={AXIS.tick} tickFormatter={formatYAxis} tickLine={false} axisLine={false} width={52} />
              <Tooltip content={<SharedTooltip />} cursor={{ stroke: "hsl(var(--muted-foreground))", strokeDasharray: "3 3" }} />
              <Line type="monotone" dataKey="p95" stroke="hsl(var(--warn))" strokeWidth={1.5} dot={false} isAnimationActive={false} />
              <Line type="monotone" dataKey="p50" stroke="hsl(var(--muted-foreground))" strokeWidth={1} dot={false} isAnimationActive={false} strokeDasharray="3 3" />
            </ComposedChart>
          </ResponsiveContainer>
        </div>

        <div className="flex items-center gap-4 text-2xs text-muted-foreground">
          <Legend color="hsl(var(--info))" label="คำขอทั้งหมด" />
          <Legend color="hsl(var(--warn))" label="OCR p95" />
          <Legend color="hsl(var(--muted-foreground))" label="OCR p50" />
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