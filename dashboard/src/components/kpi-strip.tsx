import { ArrowDownRight, ArrowRight, ArrowUpRight } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle, Skeleton } from "@/components/ui";
import type { SeriesPoint, Summary } from "@/lib/api";
import { cn, formatMs, formatNumber, formatPercent } from "@/lib/utils";

function Sparkline({ values, tone }: { values: number[]; tone: string }) {
  if (values.length < 2) {
    return <div className="h-6 w-full rounded bg-muted/40" />;
  }
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const span = max - min || 1;
  const width = 100;
  const height = 24;
  const points = values
    .map((value, index) => {
      const x = (index / (values.length - 1)) * width;
      const y = height - ((value - min) / span) * height;
      return `${x.toFixed(2)},${y.toFixed(2)}`;
    })
    .join(" ");

  return (
    <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" className="h-6 w-full">
      <polyline points={points} fill="none" stroke={tone} strokeWidth={1.25} vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

function Delta({ current, previous, invert = false }: { current: number; previous?: number; invert?: boolean }) {
  if (previous === undefined || previous === null || !Number.isFinite(previous) || previous === 0) {
    return (
      <span className="num inline-flex items-center gap-0.5 text-[11px] text-muted-foreground">
        <ArrowRight className="h-3 w-3" /> no baseline
      </span>
    );
  }
  const change = (current - previous) / previous;
  const up = change > 0.0001;
  const down = change < -0.0001;
  const bad = invert ? up : down;
  const tone = !up && !down ? "text-muted-foreground" : bad ? "text-warn" : "text-ok";
  const Icon = up ? ArrowUpRight : down ? ArrowDownRight : ArrowRight;
  return (
    <span className={cn("num inline-flex items-center gap-0.5 text-[11px]", tone)}>
      <Icon className="h-3 w-3" />
      {Math.abs(change * 100).toFixed(1)}%
      <span className="text-muted-foreground/70">vs prev</span>
    </span>
  );
}

function KpiCard({
  title,
  value,
  delta,
  spark,
  tone = "hsl(var(--info))",
  footer,
}: {
  title: string;
  value: string;
  delta?: React.ReactNode;
  spark: number[];
  tone?: string;
  footer?: React.ReactNode;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="num text-xl font-semibold leading-tight tracking-tight">{value}</div>
        <div className="mt-0.5 min-h-[16px]">{delta}</div>
        <div className="mt-1.5">
          <Sparkline values={spark} tone={tone} />
        </div>
        {footer ? <div className="mt-1 text-[11px] text-muted-foreground">{footer}</div> : null}
      </CardContent>
    </Card>
  );
}

export function KpiStrip({
  summary,
  previous,
  points,
  loading,
}: {
  summary?: Summary;
  previous?: Summary;
  points: SeriesPoint[];
  loading: boolean;
}) {
  if (loading && !summary) {
    return (
      <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-5">
        {Array.from({ length: 5 }).map((_, index) => (
          <Card key={index}>
            <CardHeader>
              <Skeleton className="h-3 w-24" />
            </CardHeader>
            <CardContent>
              <Skeleton className="h-6 w-20" />
              <Skeleton className="mt-2 h-3 w-16" />
              <Skeleton className="mt-2 h-6 w-full" />
            </CardContent>
          </Card>
        ))}
      </div>
    );
  }

  const budget = summary?.slo;
  const budgetTone =
    budget === undefined
      ? "text-muted-foreground"
      : budget.error_budget_remaining_pct <= 0
        ? "text-crit"
        : budget.error_budget_remaining_pct < 25
          ? "text-warn"
          : "text-ok";

  return (
    <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-5">
      <KpiCard
        title="Requests"
        value={formatNumber(summary?.total_requests ?? 0)}
        delta={<Delta current={summary?.total_requests ?? 0} previous={previous?.total_requests} />}
        spark={points.map((p) => p.requests)}
        footer={<span className="num">{(summary?.rps ?? 0).toFixed(3)} req/s</span>}
      />
      <KpiCard
        title="Server error rate"
        value={formatPercent(summary?.server_error_rate ?? 0)}
        delta={<Delta current={summary?.server_error_rate ?? 0} previous={previous?.server_error_rate} invert />}
        spark={points.map((p) => p.errors)}
        tone="hsl(var(--crit))"
        footer={<span className="num">{summary?.status_counts?.["5xx"] ?? 0} × 5xx</span>}
      />
      <KpiCard
        title="p95 latency"
        value={formatMs(summary?.latency_ms.p95 ?? 0)}
        delta={<Delta current={summary?.latency_ms.p95 ?? 0} previous={previous?.latency_ms?.p95} invert />}
        spark={points.map((p) => p.p95)}
        tone="hsl(var(--warn))"
        footer={
          <span className="num">
            p50 {formatMs(summary?.latency_ms.p50 ?? 0)} · p99 {formatMs(summary?.latency_ms.p99 ?? 0)}
          </span>
        }
      />
      <KpiCard
        title="Reading rejections"
        value={formatPercent(summary?.rejection_rate ?? 0)}
        delta={<Delta current={summary?.rejection_rate ?? 0} previous={previous?.rejection_rate} invert />}
        spark={points.map((p) => p.rejections)}
        tone="hsl(var(--warn))"
        footer={<span className="num">200 with success=false</span>}
      />
      <KpiCard
        title="Error budget"
        value={budget ? `${budget.error_budget_remaining_pct.toFixed(1)}%` : "—"}
        delta={
          budget ? (
            <span className={cn("num text-[11px]", budgetTone)}>
              {budget.error_budget_remaining.toFixed(2)} failures left
            </span>
          ) : undefined
        }
        spark={points.map((p) => p.errors)}
        tone="hsl(var(--ok))"
        footer={
          budget ? (
            <span className="num">
              SLO {formatPercent(budget.availability_target, 1)} · p95 ≤ {budget.latency_p95_target_ms} ms
            </span>
          ) : null
        }
      />
    </div>
  );
}