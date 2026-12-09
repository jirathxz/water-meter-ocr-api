import { AlertTriangle, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Toaster } from "sonner";

import { CommandPalette } from "@/components/command-palette";
import { EndpointsTable } from "@/components/endpoints-table";
import { KpiStrip } from "@/components/kpi-strip";
import { Sidebar, Topbar, type View } from "@/components/layout";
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
    return stored === "dark" ? "dark" : "light";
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

  return (
    <div className="flex min-h-screen bg-background">
      <Sidebar
        collapsed={collapsed}
        onToggle={() => setCollapsed((value) => !value)}
        view={view}
        onNavigate={setView}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar
          view={view}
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
          <div className="flex items-center justify-between gap-3 border-b border-crit/30 bg-crit-soft px-4 py-1.5 text-[12px] text-crit">
            <span className="flex items-center gap-1.5">
              <AlertTriangle className="h-3.5 w-3.5" />
              Could not refresh: {error}
              {lastSynced && (
                <span className="num text-crit/70">
                  · last synced {new Date(lastSynced).toLocaleTimeString("en-GB", { hour12: false })}
                </span>
              )}
            </span>
            <span className="flex items-center gap-1.5">
              <Button variant="outline" size="sm" onClick={refresh}>
                Retry
              </Button>
              <button onClick={() => setError(null)} aria-label="Dismiss" className="p-0.5 hover:text-crit/80">
                <X className="h-3.5 w-3.5" />
              </button>
            </span>
          </div>
        )}

        <main className="flex-1 space-y-2 p-3">
          {view === "overview" && (
            <>
              <KpiStrip
                summary={summary}
                previous={previous}
                points={series?.points ?? []}
                loading={loading}
              />

              <div className="grid grid-cols-1 gap-2 xl:grid-cols-12">
                <div className="xl:col-span-8">
                  <TrafficChart
                    points={series?.points ?? []}
                    stepSeconds={series?.step_seconds ?? 60}
                    onBrush={(next) => {
                      setBrush(next);
                      setTraceOffset(0);
                    }}
                    loading={loading}
                  />
                </div>
                <div className="flex flex-col gap-2 xl:col-span-4">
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

              <EndpointsTable rows={endpoints} loading={loading} onInspectPath={inspectPath} />
            </>
          )}

          {view === "endpoints" && (
            <EndpointsTable rows={endpoints} loading={loading} onInspectPath={inspectPath} />
          )}

          {view === "traces" && (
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
          )}

          {view === "test" && <TestBench requireApiKey={summary?.auth?.require_api_key} />}

          {view === "devices" && <DevicesView range={range} />}

          {brush && (
            <div className="flex items-center justify-between rounded-md border border-info/30 bg-info-soft px-3 py-1.5 text-[11px] text-info">
              <span className="num">
                Filtered to {new Date(brush.sinceMs).toLocaleTimeString("en-GB", { hour12: false })} –{" "}
                {new Date(brush.untilMs).toLocaleTimeString("en-GB", { hour12: false })} from the chart brush
              </span>
              <button onClick={() => setBrush(null)} className="underline underline-offset-2">
                Clear filter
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