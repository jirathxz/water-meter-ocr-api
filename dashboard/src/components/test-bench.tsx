import { CheckCircle2, ImageUp, Link2, Loader2, Play, ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { ApiCodeButton } from "@/components/api-code-modal";
import { BenchmarkPanel } from "@/components/benchmark-panel";
import { CopyButton } from "@/components/copy-button";
import { HttpDetails, HttpTraceBar } from "@/components/http-details";
import { ProgressCheckpoints, type CheckpointStep } from "@/components/progress-checkpoints";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { api, type HttpTrace, type ModelValidation, type OcrResult } from "@/lib/api";
import { cn, formatMs, formatPercent } from "@/lib/utils";

type InputMode = "file" | "url";
type ResultTab = "summary" | "http";

const OCR_STEPS: Omit<CheckpointStep, "status">[] = [
  { id: "upload", label: "ส่งข้อมูลภาพเข้าสู่ระบบ" },
  { id: "stage1", label: "คัดกรองคุณภาพและตรวจมิเตอร์ · SigLIP 2" },
  { id: "stage2", label: "ตรวจจับตัวเลขและแยกสีหลัก · YOLO26" },
  { id: "assemble", label: "ประกอบค่าและสรุปผล" },
];

const VALIDATE_STEPS: Omit<CheckpointStep, "status">[] = [
  { id: "connect", label: "เชื่อมต่อบริการตรวจสอบโมเดล" },
  { id: "stage1", label: "ตรวจสอบน้ำหนักและอุปกรณ์ · SigLIP 2" },
  { id: "stage2", label: "ตรวจสอบน้ำหนักและคลาส · YOLO26" },
];

function buildSteps(
  template: Omit<CheckpointStep, "status">[],
  activeIdx: number,
  errorDetail?: string,
): CheckpointStep[] {
  return template.map((s, idx) => {
    if (errorDetail && idx === activeIdx) {
      return { ...s, status: "error", detail: errorDetail };
    }
    if (idx < activeIdx) return { ...s, status: "done" };
    if (idx === activeIdx) return { ...s, status: "active" };
    return { ...s, status: "pending" };
  });
}

export function TestBench() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [mode, setMode] = useState<InputMode>("file");
  const [resultTab, setResultTab] = useState<ResultTab>("summary");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [imageUrl, setImageUrl] = useState("");
  const [urlPreviewError, setUrlPreviewError] = useState(false);
  const [running, setRunning] = useState(false);
  const [validating, setValidating] = useState(false);
  const [validation, setValidation] = useState<ModelValidation | null>(null);
  const [result, setResult] = useState<OcrResult | null>(null);
  const [httpTrace, setHttpTrace] = useState<HttpTrace | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [progressTitle, setProgressTitle] = useState("");
  const [progressPercent, setProgressPercent] = useState(0);
  const [progressText, setProgressText] = useState("");
  const [progressSteps, setProgressSteps] = useState<CheckpointStep[]>([]);
  const stageTimersRef = useRef<number[]>([]);

  function clearStageTimers() {
    for (const id of stageTimersRef.current) {
      window.clearTimeout(id);
    }
    stageTimersRef.current = [];
  }

  useEffect(() => () => clearStageTimers(), []);

  function pick(next: File | null) {
    setFile(next);
    setResult(null);
    setError(null);
    if (preview) URL.revokeObjectURL(preview);
    setPreview(next ? URL.createObjectURL(next) : null);
  }

  function switchMode(next: InputMode) {
    setMode(next);
    setResult(null);
    setError(null);
  }

  async function validate() {
    if (validating || running) return;
    clearStageTimers();
    setValidating(true);
    setError(null);
    setProgressTitle("ความคืบหน้าการตรวจสอบโมเดล");
    setProgressPercent(20);
    setProgressText(VALIDATE_STEPS[0].label);
    setProgressSteps(buildSteps(VALIDATE_STEPS, 0));

    stageTimersRef.current.push(
      window.setTimeout(() => {
        setProgressPercent(50);
        setProgressText(VALIDATE_STEPS[1].label);
        setProgressSteps(buildSteps(VALIDATE_STEPS, 1));
      }, 250),
      window.setTimeout(() => {
        setProgressPercent(80);
        setProgressText(VALIDATE_STEPS[2].label);
        setProgressSteps(buildSteps(VALIDATE_STEPS, 2));
      }, 750),
    );

    try {
      const trace = await api.validateModelDetailed();
      clearStageTimers();
      setHttpTrace(trace);
      if (trace.ok && trace.responseBody && typeof trace.responseBody === "object") {
        const res = trace.responseBody as ModelValidation;
        setValidation(res);
        if (res.valid) {
          setProgressPercent(100);
          setProgressText(`โมเดลพร้อมใช้งาน · ${formatMs(res.check_ms)}`);
          setProgressSteps(buildSteps(VALIDATE_STEPS, VALIDATE_STEPS.length));
          toast.success("โมเดลพร้อมใช้งาน", {
            description: `${res.dummy_mode ? "โหมดจำลอง" : `SigLIP 2 ${res.stage1.device} + YOLO26`} · ${formatMs(res.check_ms)}`,
          });
        } else {
          setProgressPercent(100);
          setProgressText(res.error ?? "ตรวจสอบโมเดลไม่ผ่าน");
          setProgressSteps(buildSteps(VALIDATE_STEPS, 2, res.error ?? "ไม่ผ่านการตรวจสอบ"));
          toast.error("ตรวจสอบโมเดลไม่ผ่าน", { description: res.error ?? "กรุณาตรวจสอบน้ำหนักโมเดล" });
        }
      } else {
        const msg = `HTTP ${trace.status}`;
        setProgressPercent(100);
        setProgressText(msg);
        setProgressSteps(buildSteps(VALIDATE_STEPS, 1, msg));
        toast.error("ตรวจสอบโมเดลไม่สำเร็จ", { description: msg });
      }
    } catch (cause) {
      clearStageTimers();
      const msg = cause instanceof Error ? cause.message : "ไม่สามารถตรวจสอบโมเดลได้";
      setProgressPercent(100);
      setProgressText(msg);
      setProgressSteps(buildSteps(VALIDATE_STEPS, 0, msg));
      toast.error(msg);
    } finally {
      setValidating(false);
    }
  }

  const trimmedUrl = imageUrl.trim();
  const canRun = mode === "file" ? Boolean(file) : /^https?:\/\/.+/i.test(trimmedUrl);

  async function run() {
    if (!canRun || running || validating) return;
    clearStageTimers();
    setRunning(true);
    setError(null);
    setResult(null);
    setProgressTitle("ความคืบหน้าการอ่านค่ามิเตอร์");
    setProgressPercent(15);
    setProgressText(
      mode === "file" && file ? `${OCR_STEPS[0].label} · ${file.name}` : `${OCR_STEPS[0].label} · URL`,
    );
    setProgressSteps(buildSteps(OCR_STEPS, 0));

    stageTimersRef.current.push(
      window.setTimeout(() => {
        setProgressPercent(40);
        setProgressText(OCR_STEPS[1].label);
        setProgressSteps(buildSteps(OCR_STEPS, 1));
      }, 280),
      window.setTimeout(() => {
        setProgressPercent(70);
        setProgressText(OCR_STEPS[2].label);
        setProgressSteps(buildSteps(OCR_STEPS, 2));
      }, 900),
      window.setTimeout(() => {
        setProgressPercent(90);
        setProgressText(OCR_STEPS[3].label);
        setProgressSteps(buildSteps(OCR_STEPS, 3));
      }, 1700),
    );

    try {
      const trace =
        mode === "file" && file
          ? await api.ocrUploadDetailed(file)
          : await api.ocrUrlDetailed(trimmedUrl);
      clearStageTimers();
      setHttpTrace(trace);
      if (trace.ok && trace.responseBody && typeof trace.responseBody === "object") {
        const res = trace.responseBody as OcrResult;
        setResult(res);
        if (res.success && res.data) {
          setProgressPercent(100);
          setProgressText(`อ่านค่าได้ ${res.data.raw_reading} m³ · ${formatMs(res.data.latency_ms)}`);
          setProgressSteps(buildSteps(OCR_STEPS, OCR_STEPS.length));
        } else {
          setProgressPercent(100);
          setProgressText(res.error_code ?? res.error ?? "ปฏิเสธภาพ");
          setProgressSteps(buildSteps(OCR_STEPS, 1, res.error_code ?? "ปฏิเสธภาพ"));
        }
      } else {
        const body = trace.responseBody as Record<string, unknown> | null;
        const detail = body?.detail ?? body?.error ?? `HTTP ${trace.status}`;
        const msg = typeof detail === "string" ? detail : JSON.stringify(detail);
        setError(msg);
        setProgressPercent(100);
        setProgressText(msg);
        setProgressSteps(buildSteps(OCR_STEPS, 0, msg));
      }
    } catch (cause) {
      clearStageTimers();
      const msg = cause instanceof Error ? cause.message : String(cause);
      setError(msg);
      setProgressPercent(100);
      setProgressText(msg);
      setProgressSteps(buildSteps(OCR_STEPS, 0, msg));
    } finally {
      setRunning(false);
    }
  }

  const data = result?.data;

  return (
    <div className="flex flex-col gap-3 pb-4">
      {validation && (
        <div
          className={cn(
            "flex flex-wrap items-center justify-between gap-2 rounded-xl px-4 py-2.5 text-xs",
            validation.valid ? "bg-ok-soft text-ok" : "bg-crit-soft text-crit",
          )}
        >
          <span className="flex items-center gap-2 font-medium">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            {validation.valid ? "โมเดลผ่านการตรวจสอบ" : "โมเดลไม่พร้อมใช้งาน"}
            <span className="num text-2xs opacity-80">
              {validation.dummy_mode
                ? "Dummy Mode"
                : `Stage 1: ${validation.stage1.device} · Stage 2: YOLO26`}
              {" · "}
              {formatMs(validation.check_ms)}
            </span>
          </span>
          {validation.error && <span className="num text-2xs">{validation.error}</span>}
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-12">
        <div className="flex min-w-0 flex-col xl:col-span-5">
          <Card className="flex h-full min-w-0 flex-col">
            <CardHeader className="flex-wrap">
              <CardTitle>ส่งภาพเพื่ออ่านค่า</CardTitle>
              <div className="flex flex-wrap items-center gap-1.5">
                <ApiCodeButton
                  defaultPreset={mode === "url" ? "ocr-url" : "ocr-file"}
                  imageUrl={trimmedUrl}
                />
                <Button variant="outline" size="sm" onClick={() => void validate()} disabled={validating} className="shrink-0 whitespace-nowrap">
                  {validating ? (
                    <Loader2 className="mr-1 h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <ShieldCheck className="mr-1 h-3.5 w-3.5" />
                  )}
                  {validating ? "กำลังตรวจ…" : "ตรวจสอบโมเดล"}
                </Button>
              </div>
            </CardHeader>

            <CardContent className="flex min-w-0 flex-1 flex-col gap-3">
              <div className="flex items-center rounded-lg bg-secondary/70 p-0.5 self-start">
                <button
                  type="button"
                  onClick={() => switchMode("file")}
                  className={cn(
                    "inline-flex cursor-pointer items-center gap-1.5 rounded-md px-2.5 py-1 text-2xs transition-colors",
                    mode === "file"
                      ? "bg-card font-medium text-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  <ImageUp className="h-3.5 w-3.5" />
                  อัปโหลดไฟล์
                </button>
                <button
                  type="button"
                  onClick={() => switchMode("url")}
                  className={cn(
                    "inline-flex cursor-pointer items-center gap-1.5 rounded-md px-2.5 py-1 text-2xs transition-colors",
                    mode === "url"
                      ? "bg-card font-medium text-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  <Link2 className="h-3.5 w-3.5" />
                  URL ภาพ
                </button>
              </div>

              {mode === "file" ? (
                <>
                  <button
                    type="button"
                    onClick={() => inputRef.current?.click()}
                    className={cn(
                      "flex h-[220px] w-full cursor-pointer flex-col items-center justify-center gap-1.5 overflow-hidden rounded-xl bg-secondary/40 p-3",
                      "text-muted-foreground transition-colors hover:bg-secondary/70 hover:text-foreground",
                    )}
                  >
                    {preview ? (
                      <img src={preview} alt="ภาพมิเตอร์ที่เลือก" className="max-h-full max-w-full rounded object-contain" />
                    ) : (
                      <>
                        <ImageUp className="h-6 w-6" />
                        <span className="text-xs font-medium">เลือกไฟล์ภาพมิเตอร์น้ำ</span>
                        <span className="text-2xs">รองรับ JPEG, PNG หรือ WebP</span>
                      </>
                    )}
                  </button>
                  <input
                    ref={inputRef}
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    className="hidden"
                    onChange={(event) => pick(event.target.files?.[0] ?? null)}
                  />
                </>
              ) : (
                <div className="flex flex-col gap-2">
                  <label className="text-2xs text-muted-foreground">
                    ลิงก์ URL ภาพมิเตอร์
                    <input
                      type="url"
                      value={imageUrl}
                      onChange={(event) => {
                        setImageUrl(event.target.value);
                        setUrlPreviewError(false);
                        setResult(null);
                        setError(null);
                      }}
                      placeholder="https://example.com/meter.jpg"
                      className="num mt-1 h-8 w-full rounded-lg bg-secondary/70 px-2.5 text-2xs text-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring"
                    />
                  </label>
                  <div className="flex h-[180px] w-full items-center justify-center overflow-hidden rounded-xl bg-secondary/40 p-3 text-center">
                    {trimmedUrl && /^https?:\/\/.+/i.test(trimmedUrl) && !urlPreviewError ? (
                      <img
                        src={trimmedUrl}
                        alt="ตัวอย่างภาพจาก URL"
                        onError={() => setUrlPreviewError(true)}
                        className="max-h-full max-w-full rounded object-contain"
                      />
                    ) : (
                      <div className="text-2xs text-muted-foreground">
                        {urlPreviewError
                          ? "ไม่สามารถแสดงตัวอย่างภาพจาก URL นี้ได้ แต่ยังส่งอ่านค่าได้"
                          : "วางลิงก์ URL ภาพเพื่อดูตัวอย่างและทดสอบอ่านค่า OCR"}
                      </div>
                    )}
                  </div>
                </div>
              )}

              <div className="mt-auto flex min-w-0 items-center gap-2">
                <Button onClick={() => void run()} disabled={!canRun || running} className="shrink-0 whitespace-nowrap">
                  {running ? <Loader2 className="mr-1 h-3.5 w-3.5 animate-spin" /> : <Play className="mr-1 h-3.5 w-3.5" />}
                  {running ? "กำลังอ่านค่า…" : mode === "file" ? "อ่านค่า OCR" : "อ่านค่าจาก URL"}
                </Button>
                {mode === "file" && file && (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => pick(null)}
                    disabled={running}
                    className="shrink-0 whitespace-nowrap"
                  >
                    ล้างไฟล์
                  </Button>
                )}
                {mode === "url" && imageUrl && (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setImageUrl("");
                      setUrlPreviewError(false);
                      setResult(null);
                      setError(null);
                    }}
                    disabled={running}
                    className="shrink-0 whitespace-nowrap"
                  >
                    ล้าง URL
                  </Button>
                )}
                {mode === "file" && file && (
                  <span className="num min-w-0 flex-1 truncate text-2xs text-muted-foreground" title={file.name}>
                    {file.name}
                  </span>
                )}
              </div>
            </CardContent>
          </Card>
        </div>

        <div className="flex min-w-0 flex-col xl:col-span-7">
          <Card className="flex h-full min-w-0 flex-col">
            <CardHeader className="flex-wrap">
              <div className="flex items-center gap-2">
                <CardTitle>ผลลัพธ์การอ่านค่า</CardTitle>
                {data && (
                  <span className="num text-2xs text-muted-foreground">
                    {formatMs(data.latency_ms)} · ความมั่นใจ {formatPercent(data.confidence, 1)}
                  </span>
                )}
              </div>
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
            </CardHeader>
            <CardContent className="flex min-w-0 flex-1 flex-col gap-3 overflow-auto">
              {httpTrace && <HttpTraceBar trace={httpTrace} />}

              {progressSteps.length > 0 && (
                <ProgressCheckpoints
                  title={progressTitle}
                  percent={progressPercent}
                  currentText={progressText}
                  steps={progressSteps}
                />
              )}

              {resultTab === "http" ? (
                httpTrace ? (
                  <HttpDetails trace={httpTrace} />
                ) : (
                  <div className="flex h-full min-h-[200px] flex-1 flex-col items-center justify-center text-center">
                    <div className="text-xs font-medium">ยังไม่มีข้อมูล HTTP Request</div>
                    <div className="mt-0.5 text-2xs text-muted-foreground">
                      กด "อ่านค่า OCR" หรือ "ตรวจสอบโมเดล" เพื่อดูรายละเอียด Request/Response JSON
                    </div>
                  </div>
                )
              ) : (
                <>
              {error && (
                <div className="break-words rounded-lg bg-crit-soft px-3 py-2 text-xs text-crit">
                  {error}
                </div>
              )}

              {!error && !result && !running && !validating && progressSteps.length === 0 && (
                <div className="flex h-full min-h-[220px] flex-1 flex-col items-center justify-center text-center">
                  <div className="text-xs font-medium">ยังไม่มีผลลัพธ์</div>
                  <div className="mt-0.5 text-2xs text-muted-foreground">
                    เลือกไฟล์ภาพหรือวาง URL แล้วกดปุ่มอ่านค่า OCR เพื่อดูผลลัพธ์
                  </div>
                </div>
              )}

              {result && !result.success && (
                <div className="space-y-2">
                  <div className="flex items-center gap-2">
                    <Badge tone="warn">ปฏิเสธภาพ</Badge>
                    <span className="num text-2xs text-muted-foreground">{result.error_code}</span>
                  </div>
                  <p className="break-words text-xs">{result.error}</p>
                  <p className="text-2xs text-muted-foreground">
                    การปฏิเสธภาพคือ HTTP 200 ที่อ่านค่าไม่สำเร็จ ซึ่งนับเป็นอัตราปฏิเสธภาพ ไม่ใช่ข้อผิดพลาดเซิร์ฟเวอร์ 5xx
                  </p>
                </div>
              )}

              {data && (
                <div className="space-y-3">
                  <div className="flex items-baseline gap-2">
                    <span className="num text-3xl font-semibold tracking-tight">{data.raw_reading}</span>
                    <span className="num text-2xs text-muted-foreground">m³</span>
                    <CopyButton value={data.raw_reading} label="คัดลอกค่ามิเตอร์แล้ว" className="opacity-100" />
                  </div>

                  <dl className="divide-y divide-border/30 rounded-lg bg-secondary/40">
                    <Row label="ค่าตัวเลข" value={String(data.numeric_value)} />
                    <Row label="ลูกบาศก์เมตร · หลักดำ" value={String(data.cubic_meters ?? "—")} />
                    <Row label="ทศนิยมลิตร · หลักแดง" value={String(data.liters_part ?? "—")} />
                    <Row label="การหมุนปรับเอียง" value={`${data.rotation_angle.toFixed(2)}° · ${data.rotation_method}`} />
                    <Row label="จำนวนหลักที่พบ" value={String(data.digits.length)} />
                  </dl>

                  <div>
                    <div className="mb-1 text-2xs uppercase tracking-wide text-muted-foreground/70">รายละเอียดแต่ละหลัก</div>
                    <div className="flex flex-wrap gap-1">
                      {data.digits.map((digit, index) => (
                        <span
                          key={index}
                          className={cn(
                            "num inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-2xs",
                            digit.dial_color === "red"
                              ? "bg-crit-soft text-crit"
                              : "bg-secondary",
                          )}
                          title={`ความมั่นใจ ${formatPercent(digit.confidence, 1)} · bbox ${digit.bbox.join(",")}`}
                        >
                          {digit.digit}
                          <span className="text-muted-foreground">{formatPercent(digit.confidence, 0)}</span>
                          {digit.is_half_digit && <span className="text-warn">½</span>}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              )}
                </>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      <BenchmarkPanel />
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-4 px-3 py-1.5">
      <dt className="shrink-0 text-2xs text-muted-foreground">{label}</dt>
      <dd className="num min-w-0 truncate text-right text-xs">{value}</dd>
    </div>
  );
}
