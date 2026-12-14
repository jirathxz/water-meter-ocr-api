import { Card, CardContent, CardHeader, CardTitle, Skeleton } from "@/components/ui";
import type { StatusBreakdown as Breakdown } from "@/lib/api";
import { formatNumber } from "@/lib/utils";

const CLASS_TONE: Record<string, { bar: string; text: string; label: string }> = {
  "2xx": { bar: "bg-ok", text: "text-ok", label: "สำเร็จ" },
  "3xx": { bar: "bg-info", text: "text-info", label: "เปลี่ยนเส้นทาง" },
  "4xx": { bar: "bg-warn", text: "text-warn", label: "ฝั่งผู้ใช้" },
  "5xx": { bar: "bg-crit", text: "text-crit", label: "เซิร์ฟเวอร์" },
};

export function StatusBreakdownCard({
  breakdown,
  loading,
}: {
  breakdown?: Breakdown;
  loading: boolean;
}) {
  if (loading && !breakdown) {
    return (
      <Card className="h-full">
        <CardHeader>
          <CardTitle>รหัสสถานะ HTTP</CardTitle>
        </CardHeader>
        <CardContent>
          <Skeleton className="h-40 w-full" />
        </CardContent>
      </Card>
    );
  }

  const total = breakdown?.total ?? 0;
  const classes = breakdown?.classes ?? {};
  const exact = Object.entries(breakdown?.exact ?? {});

  return (
    <Card className="h-full">
      <CardHeader>
        <CardTitle>รหัสสถานะ HTTP</CardTitle>
        <span className="num text-2xs text-muted-foreground">รวม {formatNumber(total)}</span>
      </CardHeader>
      <CardContent className="space-y-3">
        {total === 0 ? (
          <EmptyState />
        ) : (
          <>
            <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-muted">
              {(["2xx", "3xx", "4xx", "5xx"] as const).map((key) => {
                const value = classes[key] ?? 0;
                if (value === 0) return null;
                return (
                  <div
                    key={key}
                    className={CLASS_TONE[key].bar}
                    style={{ width: `${(value / total) * 100}%` }}
                    title={`${key}: ${value}`}
                  />
                );
              })}
            </div>

            <div className="space-y-1">
              <div className="grid grid-cols-[1fr_auto_4.25rem] items-center gap-2 border-b border-border/30 pb-1 text-2xs font-semibold uppercase tracking-wide text-muted-foreground/80">
                <span>กลุ่ม</span>
                <span className="text-right">จำนวน</span>
                <span className="text-right">สัดส่วน</span>
              </div>
              {(["2xx", "3xx", "4xx", "5xx"] as const).map((key) => {
                const value = classes[key] ?? 0;
                const pct = total ? (value / total) * 100 : 0;
                return (
                  <div key={key} className="grid grid-cols-[1fr_auto_4.25rem] items-center gap-2 text-xs">
                    <span className="flex items-center gap-1.5">
                      <span className={`inline-block h-1.5 w-1.5 rounded-full ${CLASS_TONE[key].bar}`} />
                      <span className="num">{key}</span>
                      <span className="text-muted-foreground">{CLASS_TONE[key].label}</span>
                    </span>
                    <span className="num text-right">{formatNumber(value)}</span>
                    <span className="num text-right text-muted-foreground">{pct.toFixed(1)}%</span>
                  </div>
                );
              })}
            </div>

            {exact.length > 0 && (
              <div className="border-t border-border/30 pt-2">
                <div className="mb-1 text-2xs uppercase tracking-wide text-muted-foreground/70">รหัสที่พบ</div>
                <div className="flex flex-wrap gap-1">
                  {exact.map(([code, count]) => (
                    <span
                      key={code}
                      className="num inline-flex items-center gap-1 rounded-md bg-secondary/70 px-1.5 py-0 text-2xs"
                    >
                      {code}
                      <span className="text-muted-foreground">{count}</span>
                    </span>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

function EmptyState() {
  return (
    <div className="py-6 text-center">
      <div className="text-xs font-medium">ยังไม่มีคำขอในช่วงเวลานี้</div>
      <div className="mt-0.5 text-2xs text-muted-foreground">
        ลองส่งคำขอ OCR หรือขยายช่วงเวลาดูข้อมูล
      </div>
    </div>
  );
}