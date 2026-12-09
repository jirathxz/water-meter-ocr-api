import {
  Activity,
  Bot,
  ChevronsLeft,
  ChevronsRight,
  FlaskConical,
  Gauge,
  HardDrive,
  ListTree,
  Moon,
  RefreshCw,
  Search,
  ShieldAlert,
  Sun,
} from "lucide-react";
import type * as React from "react";

import { Badge, Button } from "@/components/ui";
import { RANGES, RANGE_LABELS, type RangeKey } from "@/lib/api";
import { cn } from "@/lib/utils";

export type View = "overview" | "endpoints" | "traces" | "test" | "devices";

const OBSERVE: { id: View; label: string; icon: React.ElementType }[] = [
  { id: "overview", label: "Overview", icon: Gauge },
  { id: "endpoints", label: "Endpoints", icon: Activity },
  { id: "traces", label: "Traces", icon: ListTree },
  { id: "test", label: "Test", icon: FlaskConical },
];

const MANAGE: { id: View; label: string; icon: React.ElementType }[] = [
  { id: "devices", label: "Devices & Keys", icon: HardDrive },
];

// Listed but not built. Shown disabled rather than omitted, so the scope decision
// is visible in the product and not only in the plan document.
const NOT_IN_V1 = [{ label: "Alerts & SLOs", icon: ShieldAlert }, { label: "Audit Logs", icon: Bot }];

export function Sidebar({
  collapsed,
  onToggle,
  view,
  onNavigate,
}: {
  collapsed: boolean;
  onToggle: () => void;
  view: View;
  onNavigate: (view: View) => void;
}) {
  return (
    <aside
      className={cn(
        "sticky top-0 flex h-screen shrink-0 flex-col border-r border-border bg-card transition-[width] duration-150",
        collapsed ? "w-14" : "w-56",
      )}
    >
      <div className={cn("flex h-12 items-center gap-2 border-b border-border px-3", collapsed && "justify-center px-0")}>
        <div className="grid h-6 w-6 place-items-center rounded bg-primary text-[10px] font-bold text-primary-foreground">
          WM
        </div>
        {!collapsed && (
          <div className="min-w-0">
            <div className="truncate text-xs font-semibold leading-tight">Water Meter OCR</div>
            <div className="truncate text-[10px] leading-tight text-muted-foreground">Observability</div>
          </div>
        )}
      </div>

      <nav className="flex-1 space-y-4 overflow-y-auto px-2 py-3">
        <NavGroup title="Observe" collapsed={collapsed}>
          {OBSERVE.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => onNavigate(id)}
              title={collapsed ? label : undefined}
              className={cn(
                "flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-[13px] transition-colors",
                view === id
                  ? "bg-secondary font-medium text-foreground"
                  : "text-muted-foreground hover:bg-accent hover:text-foreground",
                collapsed && "justify-center px-0",
              )}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!collapsed && <span className="truncate">{label}</span>}
            </button>
          ))}
        </NavGroup>

        <NavGroup title="Manage" collapsed={collapsed}>
          {MANAGE.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => onNavigate(id)}
              title={collapsed ? label : undefined}
              className={cn(
                "flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-[13px] transition-colors",
                view === id
                  ? "bg-secondary font-medium text-foreground"
                  : "text-muted-foreground hover:bg-accent hover:text-foreground",
                collapsed && "justify-center px-0",
              )}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!collapsed && <span className="truncate">{label}</span>}
            </button>
          ))}
          {NOT_IN_V1.map(({ label, icon: Icon }) => (
            <div
              key={label}
              title={collapsed ? `${label} — not in v1` : undefined}
              className={cn(
                "flex w-full cursor-not-allowed items-center gap-2 rounded-md px-2 py-1.5 text-[13px] text-muted-foreground/50",
                collapsed && "justify-center px-0",
              )}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!collapsed && <span className="truncate">{label}</span>}
            </div>
          ))}
        </NavGroup>
      </nav>

      <div className="border-t border-border p-2">
        <Button variant="ghost" size="sm" className="w-full justify-center" onClick={onToggle}>
          {collapsed ? <ChevronsRight className="h-4 w-4" /> : <ChevronsLeft className="h-4 w-4" />}
          {!collapsed && <span className="ml-1 text-xs text-muted-foreground">⌘B</span>}
        </Button>
      </div>
    </aside>
  );
}

function NavGroup({
  title,
  collapsed,
  children,
}: {
  title: string;
  collapsed: boolean;
  children: React.ReactNode;
}) {
  return (
    <div>
      {!collapsed && (
        <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground/70">
          {title}
        </div>
      )}
      <div className="space-y-0.5">{children}</div>
    </div>
  );
}

export function Topbar({
  view,
  env,
  range,
  onRangeChange,
  live,
  onLiveChange,
  intervalSec,
  onIntervalChange,
  lastSynced,
  refreshing,
  onRefresh,
  onOpenPalette,
  theme,
  onToggleTheme,
}: {
  view: View;
  env?: string;
  range: RangeKey;
  onRangeChange: (r: RangeKey) => void;
  live: boolean;
  onLiveChange: (live: boolean) => void;
  intervalSec: number;
  onIntervalChange: (seconds: number) => void;
  lastSynced: number | null;
  refreshing: boolean;
  onRefresh: () => void;
  onOpenPalette: () => void;
  theme: "light" | "dark";
  onToggleTheme: () => void;
}) {
  const label =
    view === "overview"
      ? "Overview"
      : view === "endpoints"
        ? "Endpoints"
        : view === "traces"
          ? "Traces"
          : view === "test"
            ? "Test"
            : "Devices & Keys";
  return (
    <header className="sticky top-0 z-30 flex h-12 items-center justify-between gap-3 border-b border-border bg-background/95 px-4 backdrop-blur">
      <div className="flex min-w-0 items-center gap-2 text-[13px]">
        <span className="text-muted-foreground">Observability</span>
        <span className="text-muted-foreground/40">/</span>
        <span className="font-medium">{label}</span>
        {env && (
          <Badge tone="info" className="num ml-1" title="Environment declared by the server">
            {env}
          </Badge>
        )}
      </div>

      <div className="flex items-center gap-1.5">
        <div className="flex items-center rounded-md border border-border p-0.5">
          {RANGES.map((key) => (
            <button
              key={key}
              onClick={() => onRangeChange(key)}
              className={cn(
                "num rounded px-2 py-0.5 text-[11px] transition-colors",
                range === key
                  ? "bg-secondary font-medium text-foreground"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {RANGE_LABELS[key]}
            </button>
          ))}
        </div>

        <Button
          variant={live ? "subtle" : "outline"}
          size="sm"
          onClick={() => onLiveChange(!live)}
          title={live ? "Pause auto-refresh" : "Resume auto-refresh"}
        >
          <span
            className={cn(
              "mr-1 inline-block h-1.5 w-1.5 rounded-full",
              live ? "bg-ok" : "bg-muted-foreground/50",
            )}
          />
          {live ? "Live" : "Paused"}
        </Button>

        <select
          value={intervalSec}
          onChange={(event) => onIntervalChange(Number(event.target.value))}
          className="num h-7 rounded-md border border-border bg-background px-1 text-[11px] text-muted-foreground"
          aria-label="Refresh interval"
        >
          <option value={5}>5s</option>
          <option value={30}>30s</option>
          <option value={60}>60s</option>
        </select>

        <Button variant="outline" size="icon" onClick={onRefresh} title="Refresh now">
          <RefreshCw className={cn("h-3.5 w-3.5", refreshing && "animate-spin")} />
        </Button>

        <Button variant="outline" size="sm" onClick={onOpenPalette} title="Command palette">
          <Search className="mr-1 h-3.5 w-3.5" />
          <span className="num text-[11px] text-muted-foreground">⌘K</span>
        </Button>

        <Button variant="outline" size="icon" onClick={onToggleTheme} title="Toggle theme">
          {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
        </Button>

        <span className="num ml-1 hidden text-[11px] text-muted-foreground lg:inline">
          {lastSynced ? `synced ${new Date(lastSynced).toLocaleTimeString("en-GB", { hour12: false })}` : "not synced"}
        </span>
      </div>
    </header>
  );
}