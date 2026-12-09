import { ImageUp, Loader2, Play } from "lucide-react";
import { useRef, useState } from "react";

import { CopyButton } from "@/components/copy-button";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { api, type OcrResult } from "@/lib/api";
import { cn, formatMs, formatPercent } from "@/lib/utils";

export function TestBench({ requireApiKey }: { requireApiKey?: boolean }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [apiKey, setApiKey] = useState(() => localStorage.getItem("wm-api-key") ?? "");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<OcrResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  function pick(next: File | null) {
    setFile(next);
    setResult(null);
    setError(null);
    if (preview) URL.revokeObjectURL(preview);
    setPreview(next ? URL.createObjectURL(next) : null);
  }

  async function run() {
    if (!file || running) return;
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const key = apiKey.trim() || undefined;
      if (key) localStorage.setItem("wm-api-key", key);
      setResult(await api.ocrUpload(file, key));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setRunning(false);
    }
  }

  const data = result?.data;

  return (
    <div className="grid grid-cols-1 gap-2 xl:grid-cols-12">
      <div className="xl:col-span-5">
        <Card className="flex h-full flex-col">
          <CardHeader>
            <CardTitle>Send an image</CardTitle>
            {requireApiKey && <Badge tone="warn">API key required</Badge>}
          </CardHeader>
          <CardContent className="flex flex-1 flex-col gap-2">
            <button
              onClick={() => inputRef.current?.click()}
              className={cn(
                "flex min-h-[180px] w-full flex-col items-center justify-center gap-1 rounded-md border border-dashed border-border",
                "text-muted-foreground transition-colors hover:border-ring hover:text-foreground",
              )}
            >
              {preview ? (
                <img src={preview} alt="Selected meter" className="max-h-[220px] w-auto rounded" />
              ) : (
                <>
                  <ImageUp className="h-6 w-6" />
                  <span className="text-[12px] font-medium">Choose a meter photo</span>
                  <span className="text-[11px]">JPEG, PNG or WebP</span>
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

            <label className="text-[11px] text-muted-foreground">
              API key {requireApiKey ? "" : "(optional — only needed when keys are enforced)"}
              <input
                value={apiKey}
                onChange={(event) => setApiKey(event.target.value)}
                placeholder="wmk_…"
                className="num mt-0.5 h-7 w-full rounded-md border border-border bg-background px-2 text-[11px] text-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring"
              />
            </label>

            <div className="mt-auto flex items-center gap-1.5">
              <Button onClick={run} disabled={!file || running}>
                {running ? <Loader2 className="mr-1 h-3.5 w-3.5 animate-spin" /> : <Play className="mr-1 h-3.5 w-3.5" />}
                {running ? "Reading…" : "Run OCR"}
              </Button>
              {file && (
                <Button variant="ghost" size="sm" onClick={() => pick(null)} disabled={running}>
                  Clear
                </Button>
              )}
              {file && <span className="num truncate text-[11px] text-muted-foreground">{file.name}</span>}
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="xl:col-span-7">
        <Card className="flex h-full flex-col">
          <CardHeader>
            <CardTitle>Result</CardTitle>
            {data && (
              <span className="num text-[11px] text-muted-foreground">
                {formatMs(data.latency_ms)} · confidence {formatPercent(data.confidence, 1)}
              </span>
            )}
          </CardHeader>
          <CardContent className="flex-1">
            {error && (
              <div className="rounded-md border border-crit/30 bg-crit-soft px-3 py-2 text-[12px] text-crit">
                {error}
              </div>
            )}

            {!error && !result && (
              <div className="flex h-full min-h-[180px] flex-col items-center justify-center text-center">
                <div className="text-[12px] font-medium">No run yet</div>
                <div className="mt-0.5 text-[11px] text-muted-foreground">
                  Pick a photo and press Run OCR to see the pipeline output.
                </div>
              </div>
            )}

            {result && !result.success && (
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <Badge tone="warn">declined</Badge>
                  <span className="num text-[11px] text-muted-foreground">{result.error_code}</span>
                </div>
                <p className="text-[12px]">{result.error}</p>
                <p className="text-[11px] text-muted-foreground">
                  A declined reading is HTTP 200 with success=false — it counts as a reading rejection, not a
                  server error.
                </p>
              </div>
            )}

            {data && (
              <div className="space-y-3">
                <div className="flex items-baseline gap-2">
                  <span className="num text-3xl font-semibold tracking-tight">{data.raw_reading}</span>
                  <span className="num text-[11px] text-muted-foreground">m³</span>
                  <CopyButton value={data.raw_reading} label="Reading copied" className="opacity-100" />
                </div>

                <dl className="divide-y divide-border rounded-md border border-border">
                  <Row label="Numeric value" value={String(data.numeric_value)} />
                  <Row label="Cubic metres" value={String(data.cubic_meters ?? "—")} />
                  <Row label="Litres part" value={String(data.liters_part ?? "—")} />
                  <Row label="Rotation" value={`${data.rotation_angle.toFixed(2)}° via ${data.rotation_method}`} />
                  <Row label="Digits" value={String(data.digits.length)} />
                </dl>

                <div>
                  <div className="mb-1 text-[10px] uppercase tracking-wide text-muted-foreground/70">digits</div>
                  <div className="flex flex-wrap gap-1">
                    {data.digits.map((digit, index) => (
                      <span
                        key={index}
                        className={cn(
                          "num inline-flex items-center gap-1 rounded border px-1.5 py-0 text-[11px]",
                          digit.dial_color === "red"
                            ? "border-crit/30 bg-crit-soft text-crit"
                            : "border-border bg-secondary",
                        )}
                        title={`confidence ${formatPercent(digit.confidence, 1)} · bbox ${digit.bbox.join(",")}`}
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
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between px-3 py-1.5">
      <dt className="text-[11px] text-muted-foreground">{label}</dt>
      <dd className="num text-[12px]">{value}</dd>
    </div>
  );
}