import { BarChart3, CheckCircle2, Loader2, Play, XCircle } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ApiCodeButton } from "@/components/api-code-modal";
import { HttpDetails, HttpTraceBar } from "@/components/http-details";
import { ProgressCheckpoints, type CheckpointStep } from "@/components/progress-checkpoints";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { api, type BenchmarkResult, type BenchmarkStreamEvent, type HttpTrace } from "@/lib/api";
import { cn, formatMs } from "@/lib/utils";

type ResultTab = "summary" | "http";

const INITIAL_BENCH_STEPS: CheckpointStep[] = [
  { id: "dataset", label: "ตรวจสอบชุดข้อมูลและอ่านรายการภาพ", status: "pending" },
  { id: "models", label: "เตรียมโมเดลประมวลผล", status: "pending" },
  { id: "infer", label: "อ่านค่าและเปรียบเทียบทีละภาพ", status: "pending" },
  { id: "summary", label: "สรุปผลความแม่นยำและความหน่วง", status: "pending" },
];

export function BenchmarkPanel() {
  const [datasetDir, setDatasetDir] = useState("dataset");
  const [sampleSize, setSampleSize] = useState(10);
  const [mode, setMode] = useState<"pipeline" | "stage2">("pipeline");
  const [tolerance, setTolerance] = useState(0.05);
  const [running, setRunning] = useState(false);
  const [resultTab, setResultTab] = useState<ResultTab>("summary");
  const [result, setResult] = useState<BenchmarkResult | null>(null);
  const [httpTrace, setHttpTrace] = useState<HttpTrace | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [progressVisible, setProgressVisible] = useState(false);
  const [progressPercent, setProgressPercent] = useState(0);
  const [progressText, setProgressText] = useState("");
  const [steps, setSteps] = useState<CheckpointStep[]>(INITIAL_BENCH_STEPS);

  async function runBenchmark() {
    if (running) return;
    const targetDir = datasetDir.trim() || "dataset";
    setRunning(true);
    setError(null);
    setHttpTrace(null);
    setProgressVisible(true);
    setProgressPercent(2);
    setProgressText("กำลังเชื่อมต่อ API สำหรับทดสอบชุดข้อมูล");
    setSteps(
      INITIAL_BENCH_STEPS.map((s, idx) => ({
        ...s,
        detail: undefined,
        status: idx === 0 ? "active" : "pending",
      })),
    );
    setResult({
      dataset_dir: targetDir,
      mode,
      tolerance_m3: tolerance,
      total_available: 0,
      total_tested: 0,
      exact_matches: 0,
      close_matches: 0,
      mrr_exact_pct: 0,
      mrr_close_pct: 0,
      crr_pct: 0,
      avg_latency_ms: 0,
      p95_latency_ms: 0,
      total_seconds: 0,
      items: [],
    });

    const handleStreamEvent = (ev: BenchmarkStreamEvent) => {
      if (ev.type === "checkpoint") {
        setProgressPercent(ev.percent);
        setProgressText(ev.detail ? `${ev.label} · ${ev.detail}` : ev.label);
        if (typeof ev.total_available === "number") {
          setResult((prev) => (prev ? { ...prev, total_available: ev.total_available ?? prev.total_available } : prev));
        }
        setSteps((prev) =>
          prev.map((step) => {
            if (ev.step === "dataset") {
              if (step.id === "dataset") return { ...step, status: "active", detail: ev.detail };
              return { ...step, status: "pending" };
            }
            if (ev.step === "models") {
              if (step.id === "dataset") return { ...step, status: "done" };
              if (step.id === "models") return { ...step, status: "active", detail: ev.detail };
              return { ...step, status: "pending" };
            }
            if (ev.step === "infer") {
              if (step.id === "dataset" || step.id === "models") return { ...step, status: "done" };
              if (step.id === "infer") {
                const countDetail = ev.index && ev.total ? `${ev.index}/${ev.total} · ${ev.detail ?? ""}` : ev.detail;
                return { ...step, status: "active", detail: countDetail };
              }
              return { ...step, status: "pending" };
            }
            return step;
          }),
        );
      } else if (ev.type === "progress") {
        setProgressPercent(ev.percent);
        setProgressText(`สำเร็จ ${ev.index}/${ev.total} ภาพ · ${ev.item.photo_name}`);
        setSteps((prev) =>
          prev.map((step) =>
            step.id === "infer"
              ? { ...step, status: "active", detail: `${ev.index}/${ev.total} ภาพ` }
              : step,
          ),
        );
        setResult((prev) => ({
          dataset_dir: prev?.dataset_dir ?? targetDir,
          mode,
          tolerance_m3: tolerance,
          total_available: prev?.total_available ?? ev.total,
          ...ev.stats,
          items: [...(prev?.items ?? []), ev.item],
        }));
      } else if (ev.type === "done") {
        setProgressPercent(100);
        setProgressText(ev.detail ? `${ev.label} · ${ev.detail}` : ev.label);
        setSteps((prev) =>
          prev.map((step) => {
            if (step.id === "summary") return { ...step, status: "done", detail: ev.detail };
            return { ...step, status: "done" };
          }),
        );
        setResult(ev.result);
      }
    };

    try {
      const trace = await api.validateBenchmarkStream(
        {
          dataset_dir: targetDir,
          sample_size: sampleSize,
          mode,
          tolerance_m3: tolerance,
        },
        handleStreamEvent,
      );
      setHttpTrace(trace);
      if (trace.ok && trace.responseBody && typeof trace.responseBody === "object") {
        const res = trace.responseBody as BenchmarkResult;
        setResult(res);
        toast.success("ทดสอบ Benchmark เสร็จสิ้น", {
          description: `ทดสอบ ${res.total_tested} ภาพ · ตรงเป๊ะ ${res.mrr_exact_pct}% · ใกล้เคียง ${res.mrr_close_pct}%`,
        });
      } else {
        const body = trace.responseBody as Record<string, unknown> | null;
        const detail = body?.detail ?? body?.error ?? `HTTP ${trace.status}`;
        const msg = typeof detail === "string" ? detail : JSON.stringify(detail);
        setError(msg);
        setSteps((prev) =>
          prev.map((s) => (s.status === "active" ? { ...s, status: "error", detail: msg } : s)),
        );
        toast.error("รัน Benchmark ไม่สำเร็จ", { description: msg });
      }
    } catch (cause) {
      const msg = cause instanceof Error ? cause.message : "ไม่สามารถรัน Benchmark ได้";
      setError(msg);
      setSteps((prev) =>
        prev.map((s) => (s.status === "active" ? { ...s, status: "error", detail: msg } : s)),
      );
      toast.error("รัน Benchmark ไม่สำเร็จ", { description: msg });
    } finally {
      setRunning(false);
    }
  }

  return (
    <Card className="min-w-0 shrink-0">
      <CardHeader className="flex-wrap">
        <div className="flex items-center gap-2">
          <BarChart3 className="h-4 w-4 text-muted-foreground" />
          <CardTitle>ทดสอบ Benchmark ชุดข้อมูล</CardTitle>
          {result && (
            <span className="num text-2xs text-muted-foreground">
              ทดสอบ {result.total_tested}/{result.total_available} ภาพ · {result.total_seconds}s
            </span>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <ApiCodeButton
            defaultPreset="benchmark"
            benchmark={{
              dataset_dir: datasetDir.trim() || "dataset",
              sample_size: sampleSize,
              mode,
              tolerance_m3: tolerance,
            }}
          />
          <div className="flex items-center rounded-lg bg-secondary/70 p-0.5">
          <button
            type="button"
            onClick={() => setResultTab("summary")}
            className={cn(
              "cursor-pointer rounded-md px-2.5 py-0.5 text-2xs transition-colors",
              resultTab === "summary"
                ? "bg-card font-medium text-foreground"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            สรุปผล
          </button>
          <button
            type="button"
            onClick={() => setResultTab("http")}
            className={cn(
              "cursor-pointer rounded-md px-2.5 py-0.5 text-2xs transition-colors",
              resultTab === "http"
                ? "bg-card font-medium text-foreground"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            HTTP &amp; JSON
          </button>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
        {/* แถบ Config */}
        <div className="flex flex-wrap items-end gap-2.5 rounded-xl bg-secondary/45 p-3">
          <label className="min-w-[180px] flex-1 text-2xs text-muted-foreground">
            โฟลเดอร์ชุดข้อมูล
            <input
              value={datasetDir}
              onChange={(event) => setDatasetDir(event.target.value)}
              placeholder="dataset"
              className="num mt-1 h-8 w-full rounded-lg bg-card px-2.5 text-2xs text-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring"
            />
          </label>

          <label className="w-28 text-2xs text-muted-foreground">
            จำนวนภาพ
            <select
              value={sampleSize}
              onChange={(event) => setSampleSize(Number(event.target.value))}
              className="num mt-1 h-8 w-full cursor-pointer rounded-lg bg-card px-2 text-2xs text-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring"
            >
              <option value={5}>5 ภาพ</option>
              <option value={10}>10 ภาพ</option>
              <option value={25}>25 ภาพ</option>
              <option value={50}>50 ภาพ</option>
              <option value={100}>100 ภาพ</option>
            </select>
          </label>

          <label className="w-44 text-2xs text-muted-foreground">
            โหมดประมวลผล
            <select
              value={mode}
              onChange={(event) => setMode(event.target.value as "pipeline" | "stage2")}
              className="mt-1 h-8 w-full cursor-pointer rounded-lg bg-card px-2 text-2xs text-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring"
            >
              <option value="pipeline">เต็มระบบ 2 ขั้นตอน</option>
              <option value="stage2">เฉพาะขั้นตรวจจับตัวเลข</option>
            </select>
          </label>

          <label className="w-32 text-2xs text-muted-foreground">
            เกณฑ์คลาดเคลื่อน
            <select
              value={tolerance}
              onChange={(event) => setTolerance(Number(event.target.value))}
              className="num mt-1 h-8 w-full cursor-pointer rounded-lg bg-card px-2 text-2xs text-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring"
            >
              <option value={0}>±0.00 m³</option>
              <option value={0.05}>±0.05 m³</option>
              <option value={0.1}>±0.10 m³</option>
            </select>
          </label>

          <Button onClick={() => void runBenchmark()} disabled={running} className="shrink-0">
            {running ? <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" /> : <Play className="mr-1.5 h-3.5 w-3.5" />}
            {running ? "กำลังทดสอบ…" : "เริ่มทดสอบ Benchmark"}
          </Button>
        </div>

        {httpTrace && <HttpTraceBar trace={httpTrace} />}

        {progressVisible && (
          <ProgressCheckpoints
            title={running ? "ความคืบหน้าการทดสอบชุดข้อมูล" : "สถานะการทดสอบล่าสุด"}
            percent={progressPercent}
            currentText={progressText}
            steps={steps}
          />
        )}

        {resultTab === "http" ? (
          httpTrace ? (
            <HttpDetails trace={httpTrace} />
          ) : (
            <div className="py-6 text-center text-2xs text-muted-foreground">
              กด "เริ่มทดสอบ Benchmark" เพื่อดู Request/Response HTTP และ JSON ทั้งหมด
            </div>
          )
        ) : (
          <>
            {error && (
              <div className="break-words rounded-lg bg-crit-soft px-3 py-2 text-xs text-crit">
                {error}
              </div>
            )}

            {result && (
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
              <div className="rounded-lg bg-secondary/45 px-3 py-2.5">
                <div className="label">ตรงทั้งหมด</div>
                <div className="num mt-1 text-lg font-semibold">{result.mrr_exact_pct.toFixed(1)}%</div>
                <div className="num text-2xs text-muted-foreground">
                  {result.exact_matches}/{result.total_tested} ภาพ
                </div>
              </div>
              <div className="rounded-lg bg-secondary/45 px-3 py-2.5">
                <div className="label">ใกล้เคียง ≤ {result.tolerance_m3} m³</div>
                <div className="num mt-1 text-lg font-semibold text-ok">{result.mrr_close_pct.toFixed(1)}%</div>
                <div className="num text-2xs text-muted-foreground">
                  {result.close_matches}/{result.total_tested} ภาพ
                </div>
              </div>
              <div className="rounded-lg bg-secondary/45 px-3 py-2.5">
                <div className="label">ความแม่นยำรายหลัก</div>
                <div className="num mt-1 text-lg font-semibold">{result.crr_pct.toFixed(1)}%</div>
                <div className="text-2xs text-muted-foreground">เทียบตำแหน่งหลักขวา→ซ้าย</div>
              </div>
              <div className="rounded-lg bg-secondary/45 px-3 py-2.5">
                <div className="label">ความหน่วงเฉลี่ย / p95</div>
                <div className="num mt-1 text-lg font-semibold">{formatMs(result.avg_latency_ms)}</div>
                <div className="num text-2xs text-muted-foreground">p95 {formatMs(result.p95_latency_ms)}</div>
              </div>
            </div>

            <div className="max-h-[260px] overflow-auto rounded-lg bg-secondary/30">
              <table className="w-full min-w-[620px] border-collapse">
                <thead className="sticky top-0 bg-card/95 backdrop-blur-xs">
                  <tr>
                    <th className="px-3 py-1.5 text-left text-2xs font-semibold uppercase tracking-wide text-muted-foreground">ไฟล์ภาพ</th>
                    <th className="px-3 py-1.5 text-right text-2xs font-semibold uppercase tracking-wide text-muted-foreground">ค่าจริง</th>
                    <th className="px-3 py-1.5 text-right text-2xs font-semibold uppercase tracking-wide text-muted-foreground">ค่าที่อ่านได้</th>
                    <th className="px-3 py-1.5 text-right text-2xs font-semibold uppercase tracking-wide text-muted-foreground">คลาดเคลื่อน</th>
                    <th className="px-3 py-1.5 text-left text-2xs font-semibold uppercase tracking-wide text-muted-foreground">ผลลัพธ์</th>
                    <th className="px-3 py-1.5 text-right text-2xs font-semibold uppercase tracking-wide text-muted-foreground">เวลา</th>
                  </tr>
                </thead>
                <tbody>
                  {result.items.map((item) => (
                    <tr key={item.photo_name} className="border-b border-border/30 last:border-0 hover:bg-secondary/35">
                      <td className="num max-w-[200px] truncate px-3 py-1.5 text-xs">{item.photo_name}</td>
                      <td className="num px-3 py-1.5 text-right text-xs">{item.ground_truth.toFixed(3)}</td>
                      <td className="num px-3 py-1.5 text-right text-xs">{item.pred_reading}</td>
                      <td className={cn("num px-3 py-1.5 text-right text-xs", !item.close && "text-warn")}>
                        {item.abs_error !== null ? item.abs_error.toFixed(3) : "—"}
                      </td>
                      <td className="px-3 py-1.5">
                        {item.error ? (
                          <Badge tone="crit" className="num">
                            <XCircle className="mr-1 h-3 w-3" />
                            {item.error}
                          </Badge>
                        ) : item.exact ? (
                          <Badge tone="ok">
                            <CheckCircle2 className="mr-1 h-3 w-3" />
                            ตรงเป๊ะ
                          </Badge>
                        ) : item.close ? (
                          <Badge tone="info">ใกล้เคียง</Badge>
                        ) : (
                          <Badge tone="warn">คลาดเคลื่อน</Badge>
                        )}
                      </td>
                      <td className="num px-3 py-1.5 text-right text-xs text-muted-foreground">
                        {formatMs(item.latency_ms)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
          </>
        )}
      </CardContent>
    </Card>
  );
}
