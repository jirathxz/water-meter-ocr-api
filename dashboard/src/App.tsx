import { AlertTriangle, BarChart3, Loader2, ShieldCheck, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { toast, Toaster } from "sonner";

import { CommandPalette } from "@/components/command-palette";
import { EndpointsTable } from "@/components/endpoints-table";
import { KpiStrip } from "@/components/kpi-strip";
import { Sidebar, Topbar, type View } from "@/components/layout";
import { PageHeader } from "@/components/page-header";
import { RecentIssues } from "@/components/recent-issues";
import { StatusBreakdownCard } from "@/components/status-breakdown";
import { TestBench } from "@/components/test-bench";
import { DevicesView } from "@/components/devices-view";
import { TrafficChart, type BrushRange } from "@/components/traffic-chart";
import { TracesView } from "@/components/traces-view";
import { Button } from "@/components/ui";
import {
  api,
  type EndpointRow,
  type RangeKey,
  type Series,
  type StatusBreakdown,
  type Summary,
  type TraceList,
} from "@/lib/api";

const RANGE_MS: Record<RangeKey, number> = {
  "15m": 15 * 60_000,
  "1h": 60 * 60_000,
  "6h": 6 * 60 * 60_000,
  "24h": 24 * 60 * 60_000,
  "7d": 7 * 24 * 60 * 60_000,
};

const TRACE_PAGE_SIZE = 50;

const VIEWS: View[] = ["overview", "endpoints", "traces", "test", "devices"];

/** Keep the current view in the URL hash so a refresh or a shared link lands on it. */
function readViewFromHash(): View {
  const candidate = window.location.hash.replace("#", "").trim() as View;
  return VIEWS.includes(candidate) ? candidate : "overview";
}

export default function App() {
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    const stored = localStorage.getItem("wm-theme");
    return stored === "light" ? "light" : "dark";
  });
  const [collapsed, setCollapsed] = useState(false);
  const [view, setView] = useState<View>(readViewFromHash);
  const [range, setRange] = useState<RangeKey>("1h");
  const [live, setLive] = useState(true);
  const [intervalSec, setIntervalSec] = useState(30);
  const [tick, setTick] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const [lastSynced, setLastSynced] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [brush, setBrush] = useState<BrushRange>(null);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [statusFilter, setStatusFilter] = useState<string | undefined>(undefined);
  const [pathFilter, setPathFilter] = useState<string | undefined>(undefined);
  const [traceOffset, setTraceOffset] = useState(0);
  const [focusTraceId, setFocusTraceId] = useState<string | null>(null);
  const [validatingModel, setValidatingModel] = useState(false);

  const [summary, setSummary] = useState<Summary>();
  const [previous, setPrevious] = useState<Summary>();
  const [series, setSeries] = useState<Series>();
  const [endpoints, setEndpoints] = useState<EndpointRow[]>([]);
  const [statusCodes, setStatusCodes] = useState<StatusBreakdown>();
  const [traces, setTraces] = useState<TraceList>();
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    localStorage.setItem("wm-theme", theme);
  }, [theme]);

  useEffect(() => {
    if (readViewFromHash() !== view) window.location.hash = view;
  }, [view]);

  useEffect(() => {
    function onHashChange() {
      setView(readViewFromHash());
    }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const meta = event.metaKey || event.ctrlKey;
      if (!meta) return;
      const key = event.key.toLowerCase();
      if (key === "k") {
        event.preventDefault();
        setPaletteOpen((open) => !open);
      }
      if (key === "b") {
        event.preventDefault();
        setCollapsed((value) => !value);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    if (!live) return;
    const id = window.setInterval(() => setTick((value) => value + 1), intervalSec * 1000);
    return () => window.clearInterval(id);
  }, [live, intervalSec]);

  const refresh = useCallback(() => setTick((value) => value + 1), []);

  useEffect(() => {
    let cancelled = false;
    setRefreshing(true);

    const bounds = brush ? { sinceMs: brush.sinceMs, untilMs: brush.untilMs } : undefined;
    const rangeMs = RANGE_MS[range];
    const now = Date.now();
    // The preceding window of the same width, so KPI deltas compare like with like.
    const previousBounds = brush
      ? { sinceMs: brush.sinceMs - (brush.untilMs - brush.sinceMs), untilMs: brush.sinceMs }
      : { sinceMs: now - rangeMs * 2, untilMs: now - rangeMs };

    const step = Math.max(Math.round(rangeMs / 1000 / 60), 5);

    Promise.all([
      api.summary(range, bounds),
      api.summary(range, previousBounds),
      api.series(range, step, bounds),
      api.endpoints(range, bounds),
      api.statusCodes(range, bounds),
      api.traces(range, {
        sinceMs: bounds?.sinceMs,
        untilMs: bounds?.untilMs,
        limit: TRACE_PAGE_SIZE,
        offset: traceOffset,
        statusClass: statusFilter,
        path: pathFilter,
      }),
    ])
      .then(([nextSummary, nextPrevious, nextSeries, nextEndpoints, nextStatus, nextTraces]) => {
        if (cancelled) return;
        setSummary(nextSummary);
        setPrevious(nextPrevious);
        setSeries(nextSeries);
        setEndpoints(nextEndpoints.items ?? []);
        setStatusCodes(nextStatus);
        setTraces(nextTraces);
        setLastSynced(Date.now());
        setError(null);
      })
      .catch((cause) => {
        if (!cancelled) setError(cause?.message ?? String(cause));
      })
      .finally(() => {
        if (!cancelled) {
          setRefreshing(false);
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [range, tick, brush, traceOffset, statusFilter, pathFilter]);

  const inspectPath = useCallback((path: string) => {
    setPathFilter(path);
    setTraceOffset(0);
    setView("traces");
  }, []);

  const handleValidateModel = useCallback(async () => {
    if (validatingModel) return;
    setValidatingModel(true);
    try {
      const res = await api.validateModel();
      if (res.valid) {
        toast.success("โมเดลพร้อมใช้งาน", {
          description: `${res.dummy_mode ? "โหมดจำลอง" : `SigLIP 2 ${res.stage1.device} + YOLO26`} · ${res.check_ms.toFixed(0)} ms`,
        });
      } else {
        toast.error("ตรวจสอบโมเดลไม่ผ่าน", { description: res.error ?? "กรุณาตรวจสอบน้ำหนักโมเดล" });
      }
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "ไม่สามารถตรวจสอบโมเดลได้");
    } finally {
      setValidatingModel(false);
    }
  }, [validatingModel]);

  return (
    <div className="flex min-h-screen bg-background lg:h-screen lg:overflow-hidden">
      <Sidebar
        collapsed={collapsed}
        onToggle={() => setCollapsed((value) => !value)}
        view={view}
        onNavigate={setView}
        env={summary?.env}
      />

      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <Topbar
          view={view}
          onNavigate={setView}
          env={summary?.env}
          range={range}
          onRangeChange={(next) => {
            setRange(next);
            setBrush(null);
            setTraceOffset(0);
          }}
          live={live}
          onLiveChange={setLive}
          intervalSec={intervalSec}
          onIntervalChange={setIntervalSec}
          lastSynced={lastSynced}
          refreshing={refreshing}
          onRefresh={refresh}
          onOpenPalette={() => setPaletteOpen(true)}
          theme={theme}
          onToggleTheme={() => setTheme((value) => (value === "dark" ? "light" : "dark"))}
        />

        {error && (
          <div className="mx-4 mt-2 flex items-center justify-between gap-3 rounded-lg bg-crit-soft px-3.5 py-2 text-xs text-crit">
            <span className="flex min-w-0 items-center gap-1.5">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">ไม่สามารถรีเฟรชข้อมูลได้: {error}</span>
              {lastSynced && (
                <span className="num shrink-0 text-crit/70">
                  · ซิงค์ล่าสุด {new Date(lastSynced).toLocaleTimeString("en-GB", { hour12: false })}
                </span>
              )}
            </span>
            <span className="flex shrink-0 items-center gap-1.5">
              <Button variant="outline" size="sm" onClick={refresh}>
                ลองใหม่
              </Button>
              <button onClick={() => setError(null)} aria-label="ปิด" className="p-0.5 hover:text-crit/80">
                <X className="h-3.5 w-3.5" />
              </button>
            </span>
          </div>
        )}

        <main className="flex min-h-0 flex-1 flex-col gap-3 overflow-auto p-4">
          {view === "overview" && (
            <div className="flex min-h-0 flex-1 flex-col gap-3">
              <PageHeader
                title="ภาพรวมระบบ"
                description="สรุปปริมาณคำขอ อัตราผิดพลาด และความหน่วงของการอ่านค่ามิเตอร์"
                actions={
                  <div className="flex items-center gap-2">
                    <span className="num hidden text-2xs text-muted-foreground sm:inline">
                      ช่วงเวลา {range}
                      {lastSynced
                        ? ` · ซิงค์ ${new Date(lastSynced).toLocaleTimeString("en-GB", { hour12: false })}`
                        : ""}
                    </span>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => void handleValidateModel()}
                      disabled={validatingModel}
                    >
                      {validatingModel ? (
                        <Loader2 className="mr-1 h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <ShieldCheck className="mr-1 h-3.5 w-3.5" />
                      )}
                      {validatingModel ? "กำลังตรวจ…" : "ตรวจสอบโมเดล"}
                    </Button>
                    <Button variant="outline" size="sm" onClick={() => setView("test")}>
                      <BarChart3 className="mr-1 h-3.5 w-3.5" />
                      ทดสอบ Benchmark
                    </Button>
                  </div>
                }
              />

              <KpiStrip
                summary={summary}
                previous={previous}
                points={series?.points ?? []}
                loading={loading}
              />

              <div className="grid grid-cols-1 gap-3 xl:grid-cols-12">
                <div className="min-w-0 xl:col-span-8">
                  <TrafficChart
                    points={series?.points ?? []}
                    stepSeconds={series?.step_seconds ?? 60}
                    onBrush={(next) => {
                      setBrush(next);
                      setTraceOffset(0);
                    }}
                    brushed={brush !== null}
                    loading={loading}
                  />
                </div>
                <div className="flex min-w-0 flex-col gap-3 xl:col-span-4">
                  <StatusBreakdownCard breakdown={statusCodes} loading={loading} />
                  <RecentIssues
                    items={traces?.items ?? []}
                    loading={loading}
                    onOpen={(traceId) => {
                      setFocusTraceId(traceId);
                      setView("traces");
                    }}
                  />
                </div>
              </div>

              <div className="flex min-h-[240px] flex-1 flex-col">
                <EndpointsTable rows={endpoints} loading={loading} onInspectPath={inspectPath} className="flex-1" />
              </div>
            </div>
          )}

          {view === "endpoints" && (
            <div className="flex min-h-0 flex-1 flex-col gap-2">
              <PageHeader
                title="ประสิทธิภาพรายเส้นทาง"
                description="สรุปปริมาณคำขอ อัตราผิดพลาด และค่าความหน่วงแยกตาม route"
              />
              <EndpointsTable rows={endpoints} loading={loading} onInspectPath={inspectPath} className="flex-1" />
            </div>
          )}

          {view === "traces" && (
            <div className="flex min-h-0 flex-1 flex-col gap-2">
              <PageHeader
                title="บันทึกคำขอ"
                description="รายละเอียดคำขอรายครั้ง เวลาการทำงานแต่ละขั้นตอน และรหัสข้อผิดพลาด"
              />
              <TracesView
                traces={traces}
                loading={loading}
                statusFilter={statusFilter}
                onStatusFilter={(value) => {
                  setStatusFilter(value);
                  setTraceOffset(0);
                }}
                pathFilter={pathFilter}
                onClearPathFilter={() => {
                  setPathFilter(undefined);
                  setTraceOffset(0);
                }}
                onPage={setTraceOffset}
                focusTraceId={focusTraceId}
              />
            </div>
          )}

          {view === "test" && (
            <div className="flex min-h-0 flex-1 flex-col gap-2">
              <PageHeader
                title="ทดสอบอ่านค่ามิเตอร์"
                description="อัปโหลดภาพหรือระบุ URL ภาพมิเตอร์น้ำเพื่อทดสอบการอ่านค่าและตรวจสอบโมเดล"
              />
              <TestBench />
            </div>
          )}

          {view === "devices" && (
            <div className="flex min-h-0 flex-1 flex-col gap-2">
              <PageHeader
                title="อุปกรณ์และ API Keys"
                description="ลงทะเบียนอุปกรณ์ Edge ออกคีย์ และติดตามสถานะการใช้งาน"
              />
              <DevicesView range={range} />
            </div>
          )}

          {brush && (
            <div className="flex items-center justify-between rounded-lg bg-info-soft px-3.5 py-2 text-2xs text-info">
              <span className="num">
                กรองข้อมูลช่วง {new Date(brush.sinceMs).toLocaleTimeString("en-GB", { hour12: false })} –{" "}
                {new Date(brush.untilMs).toLocaleTimeString("en-GB", { hour12: false })} จากแถบเวลาบนกราฟ
              </span>
              <button onClick={() => setBrush(null)} className="cursor-pointer underline underline-offset-2">
                ล้างตัวกรอง
              </button>
            </div>
          )}
        </main>
      </div>

      <CommandPalette
        open={paletteOpen}
        onOpenChange={setPaletteOpen}
        onNavigate={setView}
        onRange={(next) => {
          setRange(next);
          setBrush(null);
        }}
        onRefresh={refresh}
        onToggleTheme={() => setTheme((value) => (value === "dark" ? "light" : "dark"))}
        onOpenTrace={(traceId) => {
          setFocusTraceId(traceId);
          setPathFilter(undefined);
          setStatusFilter(undefined);
          setView("traces");
        }}
      />

      <Toaster position="bottom-right" closeButton richColors={false} />
    </div>
  );
}