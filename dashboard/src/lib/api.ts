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

type Query = Record<string, string | number | undefined>;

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
};