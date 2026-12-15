import { Code2 } from "lucide-react";
import { useMemo, useState } from "react";

import { CopyButton } from "@/components/copy-button";
import {
  Badge,
  Button,
  Sheet,
  SheetContent,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@/components/ui";
import type { BenchmarkRequest } from "@/lib/api";
import { cn } from "@/lib/utils";

export type EndpointPreset =
  | "ocr-file"
  | "ocr-url"
  | "ocr-base64"
  | "model-validate"
  | "benchmark"
  | "health";

type Lang = "python" | "javascript" | "curl" | "powershell";

const PRESETS: { id: EndpointPreset; label: string; method: "GET" | "POST"; path: string }[] = [
  { id: "ocr-file", label: "อ่านค่าจากไฟล์ภาพ", method: "POST", path: "/api/v1/ocr/water-meter" },
  { id: "ocr-url", label: "อ่านค่าจาก URL ภาพ", method: "POST", path: "/api/v1/ocr/water-meter/url" },
  { id: "ocr-base64", label: "อ่านค่าจาก Base64", method: "POST", path: "/api/v1/ocr/water-meter/base64" },
  { id: "model-validate", label: "ตรวจสอบโมเดล", method: "POST", path: "/api/v1/model/validate" },
  { id: "benchmark", label: "ทดสอบ Benchmark", method: "POST", path: "/api/v1/benchmark/validate" },
  { id: "health", label: "ตรวจสถานะระบบ", method: "GET", path: "/health" },
];

function buildSnippet(
  preset: EndpointPreset,
  lang: Lang,
  baseUrl: string,
  options: { imageUrl?: string; benchmark?: BenchmarkRequest },
): string {
  const url = `${baseUrl}${PRESETS.find((p) => p.id === preset)?.path ?? ""}`;
  const sampleImgUrl = options.imageUrl?.trim() || "https://example.com/water-meter.jpg";
  const bench = options.benchmark ?? {
    dataset_dir: "dataset",
    sample_size: 10,
    mode: "pipeline",
    tolerance_m3: 0.05,
  };

  if (lang === "python") {
    switch (preset) {
      case "ocr-file":
        return `import httpx

with open("meter.jpg", "rb") as f:
    res = httpx.post(
        "${url}",
        files={"file": ("meter.jpg", f, "image/jpeg")},
        # headers={"X-API-Key": "wmk_your_key"},  # ใส่เมื่อเปิดบังคับใช้คีย์
        timeout=30.0,
    )
print(res.status_code, res.json())`;
      case "ocr-url":
        return `import httpx

res = httpx.post(
    "${url}",
    json={"url": "${sampleImgUrl}"},
    # headers={"X-API-Key": "wmk_your_key"},
    timeout=30.0,
)
print(res.status_code, res.json())`;
      case "ocr-base64":
        return `import base64
import httpx

with open("meter.jpg", "rb") as f:
    b64 = base64.b64encode(f.read()).decode("utf-8")

res = httpx.post(
    "${url}",
    json={"image_base64": b64},
    timeout=30.0,
)
print(res.status_code, res.json())`;
      case "model-validate":
        return `import httpx

res = httpx.post("${url}", timeout=30.0)
print(res.status_code, res.json())`;
      case "benchmark":
        return `import httpx

res = httpx.post(
    "${url}",
    json=${JSON.stringify(bench, null, 4)},
    timeout=120.0,
)
print(res.status_code, res.json())`;
      case "health":
        return `import httpx

res = httpx.get("${url}", timeout=10.0)
print(res.status_code, res.json())`;
    }
  }

  if (lang === "javascript") {
    switch (preset) {
      case "ocr-file":
        return `const form = new FormData();
form.append("file", fileInput.files[0]);

const res = await fetch("${url}", {
  method: "POST",
  // headers: { "X-API-Key": "wmk_your_key" },
  body: form,
});
const data = await res.json();
console.log(data);`;
      case "ocr-url":
        return `const res = await fetch("${url}", {
  method: "POST",
  headers: {
    "Content-Type": "application/json",
    // "X-API-Key": "wmk_your_key",
  },
  body: JSON.stringify({ url: "${sampleImgUrl}" }),
});
const data = await res.json();
console.log(data);`;
      case "ocr-base64":
        return `const res = await fetch("${url}", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ image_base64: base64String }),
});
const data = await res.json();
console.log(data);`;
      case "model-validate":
        return `const res = await fetch("${url}", { method: "POST" });
const data = await res.json();
console.log(data);`;
      case "benchmark":
        return `const res = await fetch("${url}", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(${JSON.stringify(bench, null, 2)}),
});
const data = await res.json();
console.log(data);`;
      case "health":
        return `const res = await fetch("${url}");
const data = await res.json();
console.log(data);`;
    }
  }

  if (lang === "curl") {
    switch (preset) {
      case "ocr-file":
        return `curl -X POST "${url}" \\
  -F "file=@meter.jpg;type=image/jpeg"`;
      case "ocr-url":
        return `curl -X POST "${url}" \\
  -H "Content-Type: application/json" \\
  -d '{"url":"${sampleImgUrl}"}'`;
      case "ocr-base64":
        return `curl -X POST "${url}" \\
  -H "Content-Type: application/json" \\
  -d '{"image_base64":"<BASE64_STRING>"}'`;
      case "model-validate":
        return `curl -X POST "${url}"`;
      case "benchmark":
        return `curl -X POST "${url}" \\
  -H "Content-Type: application/json" \\
  -d '${JSON.stringify(bench)}'`;
      case "health":
        return `curl "${url}"`;
    }
  }

  // PowerShell
  switch (preset) {
    case "ocr-file":
      return `curl.exe -X POST "${url}" \`
  -F "file=@meter.jpg;type=image/jpeg"`;
    case "ocr-url":
      return `$body = @{ url = "${sampleImgUrl}" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "${url}" \`
  -ContentType "application/json" -Body $body`;
    case "ocr-base64":
      return `$b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes("meter.jpg"))
$body = @{ image_base64 = $b64 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "${url}" \`
  -ContentType "application/json" -Body $body`;
    case "model-validate":
      return `Invoke-RestMethod -Method Post -Uri "${url}"`;
    case "benchmark":
      return `$body = '${JSON.stringify(bench)}'
Invoke-RestMethod -Method Post -Uri "${url}" \`
  -ContentType "application/json" -Body $body`;
    case "health":
      return `Invoke-RestMethod -Method Get -Uri "${url}"`;
  }
}

export function ApiCodeButton({
  defaultPreset = "ocr-file",
  imageUrl,
  benchmark,
  label = "สร้างโค้ดเรียก API",
}: {
  defaultPreset?: EndpointPreset;
  imageUrl?: string;
  benchmark?: BenchmarkRequest;
  label?: string;
}) {
  const [open, setOpen] = useState(false);
  const [preset, setPreset] = useState<EndpointPreset>(defaultPreset);
  const [lang, setLang] = useState<Lang>("python");
  const [customBase, setCustomBase] = useState(() =>
    typeof window !== "undefined" ? window.location.origin : "http://localhost:5000",
  );

  const activePreset = PRESETS.find((p) => p.id === preset) ?? PRESETS[0];

  const snippet = useMemo(
    () =>
      buildSnippet(preset, lang, customBase.replace(/\/+$/, ""), {
        imageUrl,
        benchmark,
      }),
    [preset, lang, customBase, imageUrl, benchmark],
  );

  return (
    <>
      <Button
        type="button"
        variant="outline"
        size="sm"
        className="shrink-0 whitespace-nowrap"
        onClick={() => {
          setPreset(defaultPreset);
          setOpen(true);
        }}
      >
        <Code2 className="mr-1 h-3.5 w-3.5" />
        {label}
      </Button>

      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent
          title="สร้างโค้ดเรียกใช้งาน API"
          description="คัดลอกตัวอย่างโค้ดภาษาต่างๆ สำหรับเชื่อมต่อกับบริการ OCR"
        >
          <div className="space-y-4">
            <label className="block text-2xs text-muted-foreground">
              ที่อยู่เซิร์ฟเวอร์หลัก
              <input
                value={customBase}
                onChange={(event) => setCustomBase(event.target.value)}
                className="num mt-1 h-8 w-full rounded-lg bg-secondary/70 px-2.5 text-2xs text-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring"
              />
            </label>

            <div className="space-y-1.5">
              <div className="label">เลือกปลายทางบริการ</div>
              <div className="flex flex-wrap gap-1.5">
                {PRESETS.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setPreset(item.id)}
                    className={cn(
                      "inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-2.5 py-1 text-2xs transition-colors",
                      preset === item.id
                        ? "bg-primary font-medium text-primary-foreground"
                        : "bg-secondary/70 text-muted-foreground hover:bg-secondary hover:text-foreground",
                    )}
                  >
                    <span className="num opacity-75">{item.method}</span>
                    <span>{item.label}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-secondary/45 px-3 py-2 text-2xs">
              <div className="flex min-w-0 items-center gap-2">
                <Badge tone="info" className="num shrink-0">
                  {activePreset.method}
                </Badge>
                <span className="num truncate text-foreground">
                  {customBase.replace(/\/+$/, "")}
                  {activePreset.path}
                </span>
              </div>
              <CopyButton value={snippet} label="คัดลอกโค้ดแล้ว" className="opacity-100" />
            </div>

            <Tabs value={lang} onValueChange={(value) => setLang(value as Lang)}>
              <TabsList>
                <TabsTrigger value="python">Python</TabsTrigger>
                <TabsTrigger value="javascript">JavaScript</TabsTrigger>
                <TabsTrigger value="curl">cURL</TabsTrigger>
                <TabsTrigger value="powershell">PowerShell</TabsTrigger>
              </TabsList>

              <TabsContent value={lang}>
                <pre className="num max-h-[340px] overflow-auto rounded-lg bg-secondary/50 p-3 text-xs leading-relaxed text-foreground">
                  {snippet}
                </pre>
              </TabsContent>
            </Tabs>
          </div>
        </SheetContent>
      </Sheet>
    </>
  );
}
