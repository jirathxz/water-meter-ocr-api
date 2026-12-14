import { CopyButton } from "@/components/copy-button";
import { Badge } from "@/components/ui";
import type { HttpTrace } from "@/lib/api";
import { formatMs } from "@/lib/utils";

export function HttpTraceBar({ trace }: { trace: HttpTrace }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-secondary/50 px-3 py-1.5 text-2xs">
      <div className="flex min-w-0 items-center gap-2">
        <Badge tone="info" className="num shrink-0">
          {trace.method}
        </Badge>
        <span className="num truncate text-foreground">{trace.url}</span>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <Badge tone={trace.ok ? "ok" : "crit"} className="num">
          {trace.status} {trace.statusText}
        </Badge>
        <span className="num text-muted-foreground">{formatMs(trace.durationMs)}</span>
      </div>
    </div>
  );
}

export function HttpDetails({ trace }: { trace: HttpTrace }) {
  const responseText =
    typeof trace.responseBody === "string"
      ? trace.responseBody
      : JSON.stringify(trace.responseBody, null, 2);

  return (
    <div className="space-y-3 text-2xs">
      <div className="space-y-1">
        <div className="label">รายละเอียดคำขอ</div>
        <pre className="num max-h-[140px] overflow-auto rounded-lg bg-secondary/45 p-2.5 text-foreground">
          {JSON.stringify(
            {
              method: trace.method,
              url: trace.url,
              headers: trace.requestHeaders,
              body: trace.requestBody,
            },
            null,
            2,
          )}
        </pre>
      </div>

      <div className="space-y-1">
        <div className="label">ส่วนหัวการตอบกลับ</div>
        <pre className="num max-h-[110px] overflow-auto rounded-lg bg-secondary/45 p-2.5 text-muted-foreground">
          {JSON.stringify(trace.responseHeaders, null, 2)}
        </pre>
      </div>

      <div className="space-y-1">
        <div className="flex items-center justify-between">
          <span className="label">ข้อมูล JSON ตอบกลับ</span>
          <CopyButton value={responseText} label="คัดลอก JSON แล้ว" className="opacity-100" />
        </div>
        <pre className="num max-h-[260px] overflow-auto rounded-lg bg-secondary/45 p-2.5 text-foreground">
          {responseText}
        </pre>
      </div>
    </div>
  );
}
