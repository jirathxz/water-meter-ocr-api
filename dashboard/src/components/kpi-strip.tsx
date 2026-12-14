import { ArrowDownRight, ArrowRight, ArrowUpRight } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle, Skeleton } from "@/components/ui";
import type { SeriesPoint, Summary } from "@/lib/api";
import { describeDelta, deltaTone } from "@/lib/metrics";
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

function Delta({
  current,
  previous,
  invert = false,
  isRatio = false,
}: {
  current: number;
  previous?: number;
  invert?: boolean;
  isRatio?: boolean;
}) {
  const delta = describeDelta(current, previous, { isRatio });
  const tone = deltaTone(delta, invert);
  const Icon =
    delta.direction === "up" ? ArrowUpRight : delta.direction === "down" ? ArrowDownRight : ArrowRight;

  return (
    <span
      className={cn(
        "num inline-flex items-center gap-0.5 text-2xs",
        tone === "warn" ? "text-warn" : "text-muted-foreground",
      )}
      title={`ช่วงก่อนหน้า: ${delta.previousLabel}`}
    >
      <Icon className="h-3 w-3" />
      {delta.label}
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
    <Card className="min-w-0">
      <CardHeader>
        <CardTitle className="truncate">{title}</CardTitle>
      </CardHeader>
      <CardContent className="min-w-0">
        <div className="metric truncate">{value}</div>
        <div className="mt-1 min-h-[16px] truncate">{delta}</div>
        <div className="mt-1.5">
          <Sparkline values={spark} tone={tone} />
        </div>
        {footer ? <div className="mt-1 truncate text-2xs text-muted-foreground">{footer}</div> : null}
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
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
      <KpiCard
        title="คำขอทั้งหมด"
        value={formatNumber(summary?.total_requests ?? 0)}
        delta={<Delta current={summary?.total_requests ?? 0} previous={previous?.total_requests} />}
        spark={points.map((p) => p.requests)}
        footer={<span className="num">{(summary?.rps ?? 0).toFixed(3)} req/s</span>}
      />
      <KpiCard
        title="อัตราผิดพลาด 5xx"
        value={formatPercent(summary?.server_error_rate ?? 0)}
        delta={<Delta current={summary?.server_error_rate ?? 0} previous={previous?.server_error_rate} invert isRatio />}
        spark={points.map((p) => p.errors)}
        tone="hsl(var(--crit))"
        footer={<span className="num">{summary?.status_counts?.["5xx"] ?? 0} × 5xx</span>}
      />
      <KpiCard
        title="ความหน่วง OCR p95"
        value={formatMs(summary?.ocr_latency_ms.p95 ?? 0)}
        delta={<Delta current={summary?.ocr_latency_ms.p95 ?? 0} previous={previous?.ocr_latency_ms?.p95} invert />}
        spark={points.map((p) => p.p95)}
        tone="hsl(var(--warn))"
        footer={
          <span className="num">
            p50 {formatMs(summary?.ocr_latency_ms.p50 ?? 0)} · p99 {formatMs(summary?.ocr_latency_ms.p99 ?? 0)}
          </span>
        }
      />
      <KpiCard
        title="อ่านค่าไม่สำเร็จ"
        value={formatPercent(summary?.rejection_rate ?? 0)}
        delta={<Delta current={summary?.rejection_rate ?? 0} previous={previous?.rejection_rate} invert isRatio />}
        spark={points.map((p) => p.rejections)}
        tone="hsl(var(--warn))"
        footer={<span className="num">ปฏิเสธภาพที่ HTTP 200</span>}
      />
      <KpiCard
        title="โควตาผิดพลาดคงเหลือ"
        value={budget ? `${budget.error_budget_remaining_pct.toFixed(1)}%` : "—"}
        delta={
          budget ? (
            <span className={cn("num text-2xs", budgetTone)}>
              เหลือ {budget.error_budget_remaining.toFixed(2)} ครั้ง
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