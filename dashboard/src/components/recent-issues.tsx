import { AlertTriangle, CheckCircle2 } from "lucide-react";

import { Badge, Card, CardContent, CardHeader, CardTitle, Skeleton } from "@/components/ui";
import type { TraceItem } from "@/lib/api";
import { cn, formatClock, formatMs, formatRelativeTime } from "@/lib/utils";

/**
 * The most recent unsuccessful requests.
 *
 * There is no alerting system in v1, so rather than invent an "active incidents"
 * list this shows what the trace store can actually prove: recent 4xx/5xx and
 * declined readings, newest first, clickable through to the trace.
 */
export function RecentIssues({
  items,
  loading,
  onOpen,
}: {
  items: TraceItem[];
  loading: boolean;
  onOpen: (traceId: string) => void;
}) {
  // A 200 on /health carries no pipeline outcome, so it must not be listed as an
  // issue. Only transport failures and declined readings count.
  const issues = items
    .filter(
      (item) =>
        item.status >= 400 || (!item.success && item.path.startsWith("/api/v1/ocr")),
    )
    .slice(0, 6);

  return (
    <Card className="flex h-full flex-col">
      <CardHeader>
        <CardTitle>ปัญหาล่าสุด</CardTitle>
        <span className="num text-2xs text-muted-foreground">
          {issues.length ? `แสดง ${issues.length} รายการ` : "ไม่มี"}
        </span>
      </CardHeader>
      <CardContent className="flex-1">
        {loading && items.length === 0 ? (
          <div className="space-y-1">
            {Array.from({ length: 3 }).map((_, index) => (
              <Skeleton key={index} className="h-6 w-full" />
            ))}
          </div>
        ) : issues.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-6 text-center">
            <CheckCircle2 className="mb-1 h-4 w-4 text-ok" />
            <div className="text-xs font-medium">ไม่พบข้อผิดพลาดในช่วงนี้</div>
            <div className="mt-0.5 text-2xs text-muted-foreground">
              ไม่มี 4xx, 5xx หรือการปฏิเสธภาพ
            </div>
          </div>
        ) : (
          <ul className="divide-y divide-border/30">
            {issues.map((item) => (
              <li key={item.trace_id}>
                <button
                  onClick={() => onOpen(item.trace_id)}
                  className="group/row flex w-full items-center gap-2 py-1 text-left hover:bg-accent/50"
                >
                  <AlertTriangle
                    className={cn(
                      "h-3 w-3 shrink-0",
                      item.status >= 500 ? "text-crit" : "text-warn",
                    )}
                  />
                  <span
                    className="num shrink-0 text-2xs text-muted-foreground"
                    title={formatClock(item.ts_ms)}
                  >
                    {formatRelativeTime(item.ts_ms)}
                  </span>
                  <Badge tone={item.status >= 500 ? "crit" : "warn"} className="num shrink-0">
                    {item.status}
                  </Badge>
                  <span className="num min-w-0 flex-1 truncate text-2xs">
                    {item.error_code ?? item.path}
                  </span>
                  <span className="num shrink-0 text-2xs text-muted-foreground">
                    {formatMs(item.latency_ms)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}