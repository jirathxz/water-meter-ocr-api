import { Card, CardContent, CardHeader, CardTitle, Skeleton } from "@/components/ui";
import type { StatusBreakdown as Breakdown } from "@/lib/api";
import { formatNumber } from "@/lib/utils";

const CLASS_TONE: Record<string, { bar: string; text: string; label: string }> = {
  "2xx": { bar: "bg-ok", text: "text-ok", label: "success" },
  "3xx": { bar: "bg-info", text: "text-info", label: "redirect" },
  "4xx": { bar: "bg-warn", text: "text-warn", label: "client" },
  "5xx": { bar: "bg-crit", text: "text-crit", label: "server" },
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
          <CardTitle>Status codes</CardTitle>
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
        <CardTitle>Status codes</CardTitle>
        <span className="num text-[11px] text-muted-foreground">{formatNumber(total)} total</span>
      </CardHeader>
      <CardContent className="space-y-3">
        {total === 0 ? (
          <EmptyState />
        ) : (
          <>
            <div className="flex h-2 w-full overflow-hidden rounded-full bg-muted">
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

            <div className="space-y-1.5">
              {(["2xx", "3xx", "4xx", "5xx"] as const).map((key) => {
                const value = classes[key] ?? 0;
                const pct = total ? (value / total) * 100 : 0;
                return (
                  <div key={key} className="flex items-center justify-between text-[12px]">
                    <span className="flex items-center gap-1.5">
                      <span className={`inline-block h-1.5 w-1.5 rounded-full ${CLASS_TONE[key].bar}`} />
                      <span className="num">{key}</span>
                      <span className="text-muted-foreground">{CLASS_TONE[key].label}</span>
                    </span>
                    <span className="num">
                      {formatNumber(value)}
                      <span className="ml-1 text-muted-foreground">{pct.toFixed(1)}%</span>
                    </span>
                  </div>
                );
              })}
            </div>

            {exact.length > 0 && (
              <div className="border-t border-border pt-2">
                <div className="mb-1 text-[10px] uppercase tracking-wide text-muted-foreground/70">exact</div>
                <div className="flex flex-wrap gap-1">
                  {exact.map(([code, count]) => (
                    <span
                      key={code}
                      className="num inline-flex items-center gap-1 rounded border border-border px-1.5 py-0 text-[11px]"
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
      <div className="text-[12px] font-medium">No requests in this window</div>
      <div className="mt-0.5 text-[11px] text-muted-foreground">
        Send an OCR request, or widen the time range.
      </div>
    </div>
  );
}