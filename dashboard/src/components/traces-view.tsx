import { ArrowUpRight, RotateCw } from "lucide-react";
import { useEffect, useState } from "react";

import { CopyButton } from "@/components/copy-button";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Sheet,
  SheetContent,
  Skeleton,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@/components/ui";
import { api, type TraceDetail, type TraceItem, type TraceList } from "@/lib/api";
import { cn, formatDateTime, formatMs } from "@/lib/utils";

function statusTone(statusClass: string) {
  if (statusClass === "2xx") return "ok" as const;
  if (statusClass === "3xx") return "info" as const;
  if (statusClass === "4xx") return "warn" as const;
  return "crit" as const;
}

export function TracesView({
  traces,
  loading,
  statusFilter,
  onStatusFilter,
  pathFilter,
  onClearPathFilter,
  onPage,
  focusTraceId,
}: {
  traces?: TraceList;
  loading: boolean;
  statusFilter?: string;
  onStatusFilter: (value: string | undefined) => void;
  pathFilter?: string;
  onClearPathFilter: () => void;
  onPage: (offset: number) => void;
  focusTraceId?: string | null;
}) {
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<TraceDetail | undefined>();
  const [detailLoading, setDetailLoading] = useState(false);

  useEffect(() => {
    if (focusTraceId) setSelected(focusTraceId);
  }, [focusTraceId]);

  useEffect(() => {
    if (!selected) {
      setDetail(undefined);
      return;
    }
    let cancelled = false;
    setDetailLoading(true);
    api
      .trace(selected)
      .then((data) => {
        if (!cancelled) setDetail(data);
      })
      .catch(() => {
        if (!cancelled) setDetail(undefined);
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selected]);

  const items: TraceItem[] = traces?.items ?? [];
  const total = traces?.total ?? 0;
  const offset = traces?.offset ?? 0;
  const limit = traces?.limit ?? 50;

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Recent traces</CardTitle>
          <div className="flex items-center gap-1.5">
            {pathFilter && (
              <Badge tone="info" className="num">
                {pathFilter}
                <button onClick={onClearPathFilter} className="ml-1 text-info/70 hover:text-info" title="Clear">
                  ×
                </button>
              </Badge>
            )}
            <div className="flex items-center rounded-md border border-border p-0.5">
              {[
                { id: undefined, label: "All" },
                { id: "2xx", label: "2xx" },
                { id: "4xx", label: "4xx" },
                { id: "5xx", label: "5xx" },
              ].map((option) => (
                <button
                  key={option.label}
                  onClick={() => onStatusFilter(option.id)}
                  className={cn(
                    "num rounded px-2 py-0.5 text-[11px] transition-colors",
                    statusFilter === option.id
                      ? "bg-secondary font-medium text-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {option.label}
                </button>
              ))}
            </div>
          </div>
        </CardHeader>

        <CardContent className="px-0 pb-0">
          {loading && items.length === 0 ? (
            <div className="space-y-1 px-3 pb-3">
              {Array.from({ length: 6 }).map((_, index) => (
                <Skeleton key={index} className="h-7 w-full" />
              ))}
            </div>
          ) : items.length === 0 ? (
            <div className="px-3 pb-8 pt-4 text-center">
              <div className="text-[12px] font-medium">
                {statusFilter === "5xx"
                  ? "No 5xx errors in the selected window"
                  : "No traces match the current filters"}
              </div>
              <div className="mt-0.5 text-[11px] text-muted-foreground">
                {statusFilter === "5xx" ? "That is the healthy outcome." : "Try widening the range or clearing filters."}
              </div>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse">
                <thead>
                  <tr className="border-y border-border bg-secondary/50">
                    {["Time", "Method", "Path", "Status", "Latency", "Trace ID", ""].map((header) => (
                      <th
                        key={header}
                        className="px-3 py-1.5 text-left text-[10px] font-semibold uppercase tracking-wide text-muted-foreground"
                      >
                        {header}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => (
                    <tr
                      key={item.trace_id}
                      onClick={() => setSelected(item.trace_id)}
                      className="group/row cursor-pointer border-b border-border last:border-0 hover:bg-accent/50"
                    >
                      <td className="num whitespace-nowrap px-3 py-1.5 text-[12px] text-muted-foreground">
                        {formatDateTime(item.ts_ms)}
                      </td>
                      <td className="num px-3 py-1.5 text-[12px]">{item.method}</td>
                      <td className="num px-3 py-1.5 text-[12px]">{item.path}</td>
                      <td className="px-3 py-1.5">
                        <Badge tone={statusTone(item.status_class)} className="num">
                          {item.status}
                        </Badge>
                        {item.error_code && (
                          <span className="num ml-1 text-[10px] text-muted-foreground">{item.error_code}</span>
                        )}
                      </td>
                      <td className={cn("num px-3 py-1.5 text-[12px]", item.latency_ms > 2000 && "text-warn")}>
                        {formatMs(item.latency_ms)}
                      </td>
                      <td className="px-3 py-1.5">
                        <span className="flex items-center gap-1">
                          <span className="num text-[11px] text-muted-foreground">{item.trace_id.slice(0, 12)}…</span>
                          <CopyButton value={item.trace_id} label="Trace ID copied" />
                        </span>
                      </td>
                      <td className="px-3 py-1.5 text-right">
                        <ArrowUpRight className="h-3 w-3 text-muted-foreground" />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="flex items-center justify-between border-t border-border px-3 py-2">
            <span className="num text-[11px] text-muted-foreground">
              {total === 0 ? "0" : `${offset + 1}–${Math.min(offset + limit, total)}`} of {total}
            </span>
            <div className="flex gap-1.5">
              <Button
                variant="outline"
                size="sm"
                disabled={offset <= 0}
                onClick={() => onPage(Math.max(0, offset - limit))}
              >
                Previous
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={offset + limit >= total}
                onClick={() => onPage(offset + limit)}
              >
                Next
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      <Sheet open={selected !== null} onOpenChange={(open) => !open && setSelected(null)}>
        <SheetContent
          title={detail ? `${detail.method} ${detail.path}` : "Trace"}
          description={selected ?? undefined}
        >
          {detailLoading || !detail ? (
            <div className="space-y-2">
              <Skeleton className="h-6 w-48" />
              <Skeleton className="h-24 w-full" />
              <Skeleton className="h-24 w-full" />
            </div>
          ) : (
            <Tabs defaultValue="overview">
              <TabsList>
                <TabsTrigger value="overview">Overview</TabsTrigger>
                <TabsTrigger value="waterfall">Waterfall</TabsTrigger>
              </TabsList>

              <TabsContent value="overview">
                <dl className="divide-y divide-border rounded-md border border-border">
                  <Detail label="Trace ID" value={detail.trace_id} mono copyable />
                  <Detail label="Timestamp" value={formatDateTime(detail.ts_ms)} mono />
                  <Detail label="Status" value={`${detail.status} (${detail.status_class})`} mono />
                  <Detail label="Latency" value={formatMs(detail.latency_ms)} mono />
                  <Detail label="Reading produced" value={detail.success ? "yes" : "no"} mono />
                  {detail.error_code && <Detail label="Error code" value={detail.error_code} mono />}
                  <Detail label="Environment" value={detail.env} mono />
                  <Detail
                    label="Rotation"
                    value={
                      detail.rotation.duration_ms > 0
                        ? `${detail.rotation.angle.toFixed(2)}° via ${detail.rotation.method} (${formatMs(detail.rotation.duration_ms)})`
                        : "not applied"
                    }
                    mono
                  />
                </dl>
              </TabsContent>

              <TabsContent value="waterfall">
                <Waterfall detail={detail} />
              </TabsContent>
            </Tabs>
          )}
        </SheetContent>
      </Sheet>
    </>
  );
}

function Detail({
  label,
  value,
  mono,
  copyable,
}: {
  label: string;
  value: string;
  mono?: boolean;
  copyable?: boolean;
}) {
  return (
    <div className="flex items-start justify-between gap-4 px-3 py-1.5">
      <dt className="text-[11px] text-muted-foreground">{label}</dt>
      <dd className={cn("flex items-center gap-1 text-right text-[12px]", mono && "num break-all")}>
        {value}
        {copyable && <CopyButton value={value} label={`${label} copied`} />}
      </dd>
    </div>
  );
}

function Waterfall({ detail }: { detail: TraceDetail }) {
  const stages = detail.stages ?? [];
  const total = Math.max(detail.latency_ms, 1);

  if (stages.length === 0) {
    return <p className="text-[12px] text-muted-foreground">No stage timings were recorded for this trace.</p>;
  }

  return (
    <div className="space-y-2">
      {stages.map((stage) => {
        const width = Math.min((stage.duration_ms / total) * 100, 100);
        const isStage1 = stage.name.includes("Stage 1");
        return (
          <div key={stage.name}>
            <div className="mb-0.5 flex items-center justify-between text-[11px]">
              <span className="flex items-center gap-1">
                {isStage1 ? null : <RotateCw className="h-3 w-3 text-muted-foreground" />}
                {stage.name}
              </span>
              <span className="num text-muted-foreground">{formatMs(stage.duration_ms)}</span>
            </div>
            <div className="h-2 w-full rounded-sm bg-muted">
              <div
                className={cn("h-2 rounded-sm", isStage1 ? "bg-info" : "bg-warn")}
                style={{ width: `${width}%` }}
              />
            </div>
          </div>
        );
      })}
      <div className="num flex justify-between border-t border-border pt-2 text-[11px] text-muted-foreground">
        <span>total request</span>
        <span>{formatMs(detail.latency_ms)}</span>
      </div>
      <p className="text-[11px] text-muted-foreground">
        Stage timings exclude image decoding and HTTP handling, so they sum to less than the total.
      </p>
    </div>
  );
}