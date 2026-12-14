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
      <Card className="flex min-h-0 flex-1 flex-col">
        <CardHeader className="flex-wrap">
          <CardTitle>รายการคำขอล่าสุด</CardTitle>
          <div className="flex flex-wrap items-center gap-1.5">
            {pathFilter && (
              <Badge tone="info" className="num max-w-[220px] truncate">
                {pathFilter}
                <button onClick={onClearPathFilter} className="ml-1 text-info/70 hover:text-info" title="ล้างตัวกรอง">
                  ×
                </button>
              </Badge>
            )}
            <div className="flex items-center rounded-lg bg-secondary/70 p-0.5">
              {[
                { id: undefined, label: "ทั้งหมด" },
                { id: "2xx", label: "2xx" },
                { id: "4xx", label: "4xx" },
                { id: "5xx", label: "5xx" },
              ].map((option) => (
                <button
                  key={option.label}
                  onClick={() => onStatusFilter(option.id)}
                  className={cn(
                    "num cursor-pointer rounded-md px-2 py-0.5 text-2xs transition-colors",
                    statusFilter === option.id
                      ? "bg-card font-medium text-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {option.label}
                </button>
              ))}
            </div>
          </div>
        </CardHeader>

        <CardContent className="flex flex-1 flex-col overflow-auto px-0 pb-0">
          {loading && items.length === 0 ? (
            <div className="space-y-1 px-3 pb-3">
              {Array.from({ length: 6 }).map((_, index) => (
                <Skeleton key={index} className="h-6 w-full" />
              ))}
            </div>
          ) : items.length === 0 ? (
            <div className="px-3 pb-8 pt-4 text-center">
              <div className="text-xs font-medium">
                {statusFilter === "5xx"
                  ? "ไม่พบ Error 5xx ในช่วงเวลานี้"
                  : "ไม่พบบันทึกคำขอที่ตรงกับตัวกรอง"}
              </div>
              <div className="mt-0.5 text-2xs text-muted-foreground">
                {statusFilter === "5xx" ? "ระบบทำงานปกติ" : "ลองขยายช่วงเวลาหรือล้างตัวกรอง"}
              </div>
            </div>
          ) : (
            <div className="flex-1 overflow-x-auto">
              <table className="w-full min-w-[640px] border-collapse">
                <thead>
                  <tr className="bg-secondary/40">
                    {[
                      { label: "เวลา", right: false },
                      { label: "เมธอด", right: false },
                      { label: "เส้นทาง", right: false },
                      { label: "สถานะ", right: false },
                      { label: "ความหน่วง", right: true },
                      { label: "Trace ID", right: false },
                      { label: "", right: true },
                    ].map((header) => (
                      <th
                        key={header.label || "open"}
                        className={cn(
                          "px-3 py-1.5 text-2xs font-semibold uppercase tracking-wide text-muted-foreground",
                          header.right ? "text-right" : "text-left",
                        )}
                      >
                        {header.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => (
                    <tr
                      key={item.trace_id}
                      onClick={() => setSelected(item.trace_id)}
                      className="group/row cursor-pointer border-b border-border/30 last:border-0 hover:bg-secondary/35"
                    >
                      <td className="num whitespace-nowrap px-3 py-1.5 text-xs text-muted-foreground">
                        {formatDateTime(item.ts_ms)}
                      </td>
                      <td className="num px-3 py-1.5 text-xs">{item.method}</td>
                      <td className="num max-w-[240px] truncate px-3 py-1.5 text-xs">{item.path}</td>
                      <td className="px-3 py-1.5">
                        <Badge tone={statusTone(item.status_class)} className="num">
                          {item.status}
                        </Badge>
                        {item.error_code && (
                          <span className="num ml-1 text-2xs text-muted-foreground">{item.error_code}</span>
                        )}
                      </td>
                      <td
                        className={cn(
                          "num px-3 py-1.5 text-right text-xs",
                          item.latency_ms > 2000 && "text-warn",
                        )}
                      >
                        {formatMs(item.latency_ms)}
                      </td>
                      <td className="px-3 py-1.5">
                        <span className="flex items-center gap-1">
                          <span className="num text-2xs text-muted-foreground">{item.trace_id.slice(0, 12)}…</span>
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

          <div className="mt-auto flex items-center justify-between bg-secondary/25 px-4 py-2.5">
            <span className="num text-2xs text-muted-foreground">
              {total === 0 ? "0" : `${offset + 1}–${Math.min(offset + limit, total)}`} จาก {total}
            </span>
            <div className="flex gap-1.5">
              <Button
                variant="outline"
                size="sm"
                disabled={offset <= 0}
                onClick={() => onPage(Math.max(0, offset - limit))}
              >
                ก่อนหน้า
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={offset + limit >= total}
                onClick={() => onPage(offset + limit)}
              >
                ถัดไป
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
                <TabsTrigger value="overview">ข้อมูลทั่วไป</TabsTrigger>
                <TabsTrigger value="waterfall">ลำดับเวลาแต่ละขั้น</TabsTrigger>
              </TabsList>

              <TabsContent value="overview">
                <dl className="divide-y divide-border/30 rounded-lg bg-secondary/40">
                  <Detail label="Trace ID" value={detail.trace_id} mono copyable />
                  <Detail label="เวลาที่เรียก" value={formatDateTime(detail.ts_ms)} mono />
                  <Detail label="สถานะ" value={`${detail.status} (${detail.status_class})`} mono />
                  <Detail label="ความหน่วงรวม" value={formatMs(detail.latency_ms)} mono />
                  <Detail label="อ่านค่าสำเร็จ" value={detail.success ? "สำเร็จ" : "ไม่สำเร็จ"} mono />
                  {detail.error_code && <Detail label="รหัสข้อผิดพลาด" value={detail.error_code} mono />}
                  <Detail label="สภาพแวดล้อม" value={detail.env} mono />
                  <Detail
                    label="การปรับเอียงภาพ"
                    value={
                      detail.rotation.duration_ms > 0
                        ? `${detail.rotation.angle.toFixed(2)}° (${detail.rotation.method}, ${formatMs(detail.rotation.duration_ms)})`
                        : "ไม่ได้หมุนภาพ"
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
      <dt className="text-2xs text-muted-foreground">{label}</dt>
      <dd className={cn("flex items-center gap-1 text-right text-xs", mono && "num break-all")}>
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
    return <p className="text-xs text-muted-foreground">ไม่มีข้อมูลเวลาการทำงานแต่ละขั้นตอนสำหรับคำขอนี้</p>;
  }

  return (
    <div className="space-y-2">
      {stages.map((stage) => {
        const width = Math.min((stage.duration_ms / total) * 100, 100);
        const isStage1 = stage.name.includes("Stage 1");
        return (
          <div key={stage.name}>
            <div className="mb-0.5 flex items-center justify-between text-2xs">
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
      <div className="num flex justify-between border-t border-border/30 pt-2 text-2xs text-muted-foreground">
        <span>เวลารวมทั้งคำขอ</span>
        <span>{formatMs(detail.latency_ms)}</span>
      </div>
      <p className="text-2xs text-muted-foreground">
        เวลาของแต่ละ Stage ไม่รวมเวลาถอดรหัสภาพและ HTTP จึงน้อยกว่าเวลารวมเล็กน้อย
      </p>
    </div>
  );
}