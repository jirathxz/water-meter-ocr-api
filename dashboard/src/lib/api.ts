export const RANGES = ["15m", "1h", "6h", "24h", "7d"] as const;
export type RangeKey = (typeof RANGES)[number];

export const RANGE_LABELS: Record<RangeKey, string> = {
  "15m": "15m",
  "1h": "1h",
  "6h": "6h",
  "24h": "24h",
  "7d": "7d",
};

export type Summary = {
  window: { since_ms: number; until_ms: number; span_seconds: number };
  total_requests: number;
  rps: number;
  ocr_requests: number;
  status_counts: Record<string, number>;
  server_error_rate: number;
  rejection_rate: number;
  rejections: number;
  latency_ms: { p50: number; p95: number; p99: number; mean: number; max: number };
  ocr_latency_ms: { p50: number; p95: number; p99: number };
  env?: string;
  auth?: { require_api_key: boolean; admin_enabled: boolean };
  slo: {
    availability_target: number;
    availability_observed: number;
    availability_met: boolean;
    latency_p95_target_ms: number;
    latency_p95_observed_ms: number;
    latency_met: boolean;
    allowed_failures: number;
    actual_failures: number;
    error_budget_remaining: number;
    error_budget_remaining_pct: number;
  };
};

export type SeriesPoint = {
  t: number;
  requests: number;
  errors: number;
  rejections: number;
  p50: number;
  p95: number;
};

export type Series = { step_seconds: number; points: SeriesPoint[] };

export type EndpointRow = {
  path: string;
  requests: number;
  errors: number;
  rejections: number;
  error_rate: number;
  rejection_rate: number;
  p50: number;
  p95: number;
  p99: number;
  mean: number;
};

export type StatusBreakdown = {
  total: number;
  classes: Record<string, number>;
  exact: Record<string, number>;
};

export type TraceItem = {
  trace_id: string;
  ts_ms: number;
  method: string;
  path: string;
  status: number;
  status_class: string;
  latency_ms: number;
  success: boolean;
  error_code: string | null;
};

export type TraceList = { total: number; limit: number; offset: number; items: TraceItem[] };

export type TraceDetail = TraceItem & {
  rotation: { angle: number; method: string; duration_ms: number };
  stages: { name: string; duration_ms: number }[];
  env: string;
};

export type DeviceRow = {
  id: string;
  name: string;
  location: string;
  key_prefix: string;
  key_masked: string;
  revoked: boolean;
  created_at_ms: number;
  requests: number;
  error_rate: number;
  rejection_rate: number;
  p95: number;
  last_seen_ms: number | null;
  online: boolean;
};

export type DeviceList = {
  items: DeviceRow[];
  online_window_seconds: number;
  require_api_key: boolean;
  admin_enabled: boolean;
};

export type OcrDigit = {
  digit: string;
  confidence: number;
  bbox: number[];
  is_decimal: boolean;
  is_half_digit: boolean;
  dial_color: string;
  redness_score: number;
};

export type OcrResult = {
  success: boolean;
  data: {
    raw_reading: string;
    numeric_value: number;
    cubic_meters: number | null;
    liters_part: string | null;
    confidence: number;
    digits: OcrDigit[];
    latency_ms: number;
    rotation_angle: number;
    rotation_method: string;
  } | null;
  error: string | null;
  error_code: string | null;
};

type Query = Record<string, string | number | undefined>;

export type ModelValidation = {
  valid: boolean;
  dummy_mode: boolean;
  check_ms: number;
  error: string | null;
  stage1: {
    loaded: boolean;
    dummy: boolean;
    model_id: string;
    device: string;
  };
  stage2: {
    loaded: boolean;
    dummy: boolean;
    model_path: string;
  };
  rotation_enabled: boolean;
};

export type BenchmarkRequest = {
  dataset_dir: string;
  sample_size: number;
  mode: "pipeline" | "stage2";
  tolerance_m3: number;
};

export type BenchmarkItem = {
  photo_name: string;
  ground_truth: number;
  predicted: number | null;
  pred_reading: string;
  abs_error: number | null;
  exact: boolean;
  close: boolean;
  latency_ms: number;
  num_digits: number;
  error: string | null;
};

export type BenchmarkResult = {
  dataset_dir: string;
  mode: "pipeline" | "stage2";
  tolerance_m3: number;
  total_available: number;
  total_tested: number;
  exact_matches: number;
  close_matches: number;
  mrr_exact_pct: number;
  mrr_close_pct: number;
  crr_pct: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  total_seconds: number;
  items: BenchmarkItem[];
};

export type HttpTrace<T = unknown> = {
  method: string;
  url: string;
  status: number;
  statusText: string;
  ok: boolean;
  durationMs: number;
  requestHeaders: Record<string, string>;
  requestBody: unknown;
  responseHeaders: Record<string, string>;
  responseBody: T | Record<string, unknown> | string | null;
};

export type Window = { sinceMs?: number; untilMs?: number };

function windowQuery(w?: Window): Query {
  return { since_ms: w?.sinceMs, until_ms: w?.untilMs };
}

async function getJson<T>(path: string, query: Query = {}): Promise<T> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  const suffix = params.toString() ? `?${params}` : "";
  const response = await fetch(`${path}${suffix}`, { headers: { accept: "application/json" } });
  if (!response.ok) {
    throw new Error(`${path} responded ${response.status}`);
  }
  return (await response.json()) as T;
}

async function jsonFetch<T>(path: string, init: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  const text = await response.text();
  let payload: unknown = null;
  try {
    payload = text ? JSON.parse(text) : null;
  } catch {
    payload = null;
  }
  if (!response.ok) {
    const record = (payload ?? {}) as Record<string, unknown>;
    const detail = record.detail ?? record.error ?? `HTTP ${response.status}`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return payload as T;
}

async function fetchDetailed<T>(
  path: string,
  init: RequestInit,
  requestSummary: { headers?: Record<string, string>; body?: unknown } = {},
): Promise<HttpTrace<T>> {
  const started = performance.now();
  const response = await fetch(path, init);
  const durationMs = Math.round((performance.now() - started) * 100) / 100;
  const text = await response.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    parsed = text;
  }
  const responseHeaders: Record<string, string> = {};
  response.headers.forEach((value, key) => {
    responseHeaders[key] = value;
  });
  return {
    method: (init.method ?? "GET").toUpperCase(),
    url: path,
    status: response.status,
    statusText: response.statusText || (response.ok ? "OK" : "Error"),
    ok: response.ok,
    durationMs,
    requestHeaders: requestSummary.headers ?? {},
    requestBody: requestSummary.body ?? null,
    responseHeaders,
    responseBody: parsed as T,
  };
}

export type BenchmarkStreamStats = {
  total_tested: number;
  exact_matches: number;
  close_matches: number;
  mrr_exact_pct: number;
  mrr_close_pct: number;
  crr_pct: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  total_seconds: number;
};

export type BenchmarkStreamEvent =
  | {
      type: "checkpoint";
      step: "dataset" | "models" | "infer" | "summary";
      label: string;
      detail?: string;
      percent: number;
      index?: number;
      total?: number;
      total_available?: number;
    }
  | {
      type: "progress";
      index: number;
      total: number;
      percent: number;
      item: BenchmarkItem;
      stats: BenchmarkStreamStats;
    }
  | {
      type: "done";
      step?: string;
      label: string;
      detail?: string;
      percent: number;
      result: BenchmarkResult;
    };

export const api = {
  summary: (range: RangeKey, w?: Window) =>
    getJson<Summary>("/api/v1/telemetry/summary", { range, ...windowQuery(w) }),
  series: (range: RangeKey, step: number, w?: Window) =>
    getJson<Series>("/api/v1/telemetry/series", { range, step, ...windowQuery(w) }),
  endpoints: (range: RangeKey, w?: Window) =>
    getJson<{ items: EndpointRow[] }>("/api/v1/telemetry/endpoints", {
      range,
      ...windowQuery(w),
    }),
  statusCodes: (range: RangeKey, w?: Window) =>
    getJson<StatusBreakdown>("/api/v1/telemetry/status-codes", { range, ...windowQuery(w) }),
  traces: (
    range: RangeKey,
    options: { limit?: number; offset?: number; statusClass?: string; path?: string } & Window = {},
  ) =>
    getJson<TraceList>("/api/v1/telemetry/traces", {
      range,
      limit: options.limit,
      offset: options.offset,
      status_class: options.statusClass,
      path: options.path,
      since_ms: options.sinceMs,
      until_ms: options.untilMs,
    }),
  trace: (traceId: string) => getJson<TraceDetail>(`/api/v1/telemetry/traces/${traceId}`),

  devices: (range: RangeKey) => getJson<DeviceList>("/api/v1/devices", { range }),

  createDevice: (name: string, location: string, adminToken: string) =>
    jsonFetch<{ device: DeviceRow; api_key: string; notice: string }>("/api/v1/devices", {
      method: "POST",
      headers: { "content-type": "application/json", "X-Admin-Token": adminToken },
      body: JSON.stringify({ name, location }),
    }),

  rotateDevice: (deviceId: string, adminToken: string) =>
    jsonFetch<{ device: DeviceRow; api_key: string; notice: string }>(
      `/api/v1/devices/${deviceId}/rotate`,
      { method: "POST", headers: { "X-Admin-Token": adminToken } },
    ),

  deleteDevice: (deviceId: string, adminToken: string) =>
    jsonFetch<{ deleted: boolean; device_id: string }>(`/api/v1/devices/${deviceId}`, {
      method: "DELETE",
      headers: { "X-Admin-Token": adminToken },
    }),

  ocrUpload: (file: File, apiKey?: string) => {
    const form = new FormData();
    form.append("file", file);
    const headers: Record<string, string> = {};
    if (apiKey) headers["X-API-Key"] = apiKey;
    return jsonFetch<OcrResult>("/api/v1/ocr/water-meter", {
      method: "POST",
      body: form,
      headers,
    });
  },

  ocrUrl: (url: string, apiKey?: string) => {
    const headers: Record<string, string> = { "content-type": "application/json" };
    if (apiKey) headers["X-API-Key"] = apiKey;
    return jsonFetch<OcrResult>("/api/v1/ocr/water-meter/url", {
      method: "POST",
      body: JSON.stringify({ url }),
      headers,
    });
  },

  validateModel: () =>
    jsonFetch<ModelValidation>("/api/v1/model/validate", {
      method: "POST",
    }),

  ocrUploadDetailed: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return fetchDetailed<OcrResult>(
      "/api/v1/ocr/water-meter",
      { method: "POST", body: form },
      {
        headers: { "Content-Type": "multipart/form-data" },
        body: { file: { name: file.name, size_bytes: file.size, type: file.type || "application/octet-stream" } },
      },
    );
  },

  ocrUrlDetailed: (url: string) =>
    fetchDetailed<OcrResult>(
      "/api/v1/ocr/water-meter/url",
      {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ url }),
      },
      {
        headers: { "Content-Type": "application/json" },
        body: { url },
      },
    ),

  validateModelDetailed: () =>
    fetchDetailed<ModelValidation>(
      "/api/v1/model/validate",
      { method: "POST" },
      { headers: { Accept: "application/json" }, body: null },
    ),

  validateBenchmark: (payload: BenchmarkRequest) =>
    jsonFetch<BenchmarkResult>("/api/v1/benchmark/validate", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(payload),
    }),

  validateBenchmarkDetailed: (payload: BenchmarkRequest) =>
    fetchDetailed<BenchmarkResult>(
      "/api/v1/benchmark/validate",
      {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(payload),
      },
      {
        headers: { "Content-Type": "application/json" },
        body: payload,
      },
    ),

  validateBenchmarkStream: async (
    payload: BenchmarkRequest,
    onEvent: (event: BenchmarkStreamEvent) => void,
    signal?: AbortSignal,
  ): Promise<HttpTrace<BenchmarkResult>> => {
    const path = "/api/v1/benchmark/validate/stream";
    const started = performance.now();
    const response = await fetch(path, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(payload),
      signal,
    });
    const responseHeaders: Record<string, string> = {};
    response.headers.forEach((value, key) => {
      responseHeaders[key] = value;
    });

    if (!response.ok || !response.body) {
      const text = await response.text();
      let parsed: unknown = null;
      try {
        parsed = text ? JSON.parse(text) : null;
      } catch {
        parsed = text;
      }
      const durationMs = Math.round((performance.now() - started) * 100) / 100;
      return {
        method: "POST",
        url: path,
        status: response.status,
        statusText: response.statusText || "Error",
        ok: false,
        durationMs,
        requestHeaders: { "Content-Type": "application/json" },
        requestBody: payload,
        responseHeaders,
        responseBody: parsed as BenchmarkResult,
      };
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalResult: BenchmarkResult | null = null;

    const handleLine = (rawLine: string) => {
      const trimmed = rawLine.trim();
      if (!trimmed) return;
      const ev = JSON.parse(trimmed) as BenchmarkStreamEvent;
      if (ev.type === "done") {
        finalResult = ev.result;
      }
      onEvent(ev);
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let nlIdx = buffer.indexOf("\n");
      while (nlIdx !== -1) {
        const line = buffer.slice(0, nlIdx);
        buffer = buffer.slice(nlIdx + 1);
        handleLine(line);
        nlIdx = buffer.indexOf("\n");
      }
    }
    buffer += decoder.decode();
    if (buffer.trim()) {
      handleLine(buffer);
    }

    const durationMs = Math.round((performance.now() - started) * 100) / 100;
    return {
      method: "POST",
      url: path,
      status: response.status,
      statusText: response.statusText || "OK",
      ok: finalResult !== null,
      durationMs,
      requestHeaders: { "Content-Type": "application/json" },
      requestBody: payload,
      responseHeaders,
      responseBody: finalResult as unknown as BenchmarkResult,
    };
  },
};