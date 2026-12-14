import {
  Activity,
  ChevronsLeft,
  ChevronsRight,
  FlaskConical,
  Gauge,
  HardDrive,
  ListTree,
  Moon,
  RefreshCw,
  Search,
  Sun,
} from "lucide-react";
import type * as React from "react";

import { Badge, Button } from "@/components/ui";
import { RANGES, RANGE_LABELS, type RangeKey } from "@/lib/api";
import { cn } from "@/lib/utils";

export type View = "overview" | "endpoints" | "traces" | "test" | "devices";

const OBSERVE: { id: View; label: string; icon: React.ElementType }[] = [
  { id: "overview", label: "ภาพรวม", icon: Gauge },
  { id: "endpoints", label: "เส้นทาง API", icon: Activity },
  { id: "traces", label: "บันทึกคำขอ", icon: ListTree },
  { id: "test", label: "ทดสอบอ่านค่า", icon: FlaskConical },
];

const MANAGE: { id: View; label: string; icon: React.ElementType }[] = [
  { id: "devices", label: "อุปกรณ์และคีย์", icon: HardDrive },
];

export function Sidebar({
  collapsed,
  onToggle,
  view,
  onNavigate,
  env,
}: {
  collapsed: boolean;
  onToggle: () => void;
  view: View;
  onNavigate: (view: View) => void;
  env?: string;
}) {
  return (
    <aside
      className={cn(
        "sticky top-0 hidden h-screen shrink-0 flex-col bg-card/75 transition-[width] duration-150 md:flex",
        collapsed ? "w-14" : "w-52",
      )}
    >
      <div className={cn("flex h-12 items-center px-3.5", collapsed && "justify-center px-0")}>
        {collapsed ? (
          <span className="text-xs font-semibold tracking-wider text-foreground">OCR</span>
        ) : (
          <div className="min-w-0">
            <div className="truncate text-sm font-semibold tracking-tight leading-tight text-foreground">
              Water Meter OCR
            </div>
            <div className="truncate text-2xs leading-tight text-muted-foreground">
              ระบบสังเกตการณ์
            </div>
          </div>
        )}
      </div>

      <nav className="flex-1 space-y-3 overflow-y-auto px-2 py-3">
        <NavGroup title="ติดตามระบบ" collapsed={collapsed}>
          {OBSERVE.map(({ id, label, icon: Icon }) => {
            const active = view === id;
            return (
              <button
                key={id}
                onClick={() => onNavigate(id)}
                title={collapsed ? label : undefined}
                className={cn(
                  "relative flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-sm transition-colors",
                  active
                    ? "bg-secondary font-medium text-foreground"
                    : "text-muted-foreground hover:bg-accent/70 hover:text-foreground",
                  collapsed && "justify-center px-0",
                )}
              >
                {active && !collapsed && (
                  <span className="absolute left-0 top-1.5 bottom-1.5 w-0.5 rounded-r bg-primary" />
                )}
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span className="truncate">{label}</span>}
              </button>
            );
          })}
        </NavGroup>

        <NavGroup title="จัดการระบบ" collapsed={collapsed}>
          {MANAGE.map(({ id, label, icon: Icon }) => {
            const active = view === id;
            return (
              <button
                key={id}
                onClick={() => onNavigate(id)}
                title={collapsed ? label : undefined}
                className={cn(
                  "relative flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-sm transition-colors",
                  active
                    ? "bg-secondary font-medium text-foreground"
                    : "text-muted-foreground hover:bg-accent/70 hover:text-foreground",
                  collapsed && "justify-center px-0",
                )}
              >
                {active && !collapsed && (
                  <span className="absolute left-0 top-1.5 bottom-1.5 w-0.5 rounded-r bg-primary" />
                )}
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span className="truncate">{label}</span>}
              </button>
            );
          })}
        </NavGroup>
      </nav>

      <div className="space-y-1.5 p-2.5">
        {!collapsed && (
          <div className="flex items-center justify-between px-1.5 text-2xs text-muted-foreground">
            <Badge tone="info" className="num">
              {env || "local"}
            </Badge>
            <span className="num">v0.1.0</span>
          </div>
        )}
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
        <div className="px-2.5 pb-1.5 text-2xs font-semibold uppercase tracking-wider text-muted-foreground/70">
          {title}
        </div>
      )}
      <div className="space-y-0.5">{children}</div>
    </div>
  );
}

export function Topbar({
  view,
  onNavigate,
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
  onNavigate: (view: View) => void;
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
      ? "ภาพรวม"
      : view === "endpoints"
        ? "เส้นทาง API"
        : view === "traces"
          ? "บันทึกคำขอ"
          : view === "test"
            ? "ทดสอบอ่านค่า"
            : "อุปกรณ์และคีย์";
  const allViews = [...OBSERVE, ...MANAGE];
  return (
    <header className="sticky top-0 z-30 flex min-h-12 flex-wrap items-center justify-between gap-2 bg-background/80 px-4 py-1.5 backdrop-blur-md">
      <div className="flex min-w-0 items-center gap-2 text-sm">
        <span className="hidden text-muted-foreground sm:inline">Water Meter OCR</span>
        <span className="hidden text-muted-foreground/40 sm:inline">/</span>
        <span className="truncate font-medium">{label}</span>
        {env && (
          <Badge tone="info" className="num ml-1" title="สภาพแวดล้อมของเซิร์ฟเวอร์">
            {env}
          </Badge>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-1.5">
        <select
          value={view}
          onChange={(event) => onNavigate(event.target.value as View)}
          aria-label="เลือกหน้า"
          className="h-7 cursor-pointer rounded-lg bg-secondary/70 px-2 text-xs text-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring md:hidden"
        >
          {allViews.map((item) => (
            <option key={item.id} value={item.id}>
              {item.label}
            </option>
          ))}
        </select>

        <div className="flex items-center rounded-lg bg-secondary/70 p-0.5">
          {RANGES.map((key) => (
            <button
              key={key}
              onClick={() => onRangeChange(key)}
              className={cn(
                "num cursor-pointer rounded-md px-2 py-0.5 text-2xs transition-colors",
                range === key
                  ? "bg-card font-medium text-foreground"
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
          title={live ? "หยุดรีเฟรชอัตโนมัติ" : "เปิดรีเฟรชอัตโนมัติ"}
        >
          <span
            className={cn(
              "mr-1 inline-block h-1.5 w-1.5 rounded-full",
              live ? "bg-ok" : "bg-muted-foreground/50",
            )}
          />
          {live ? "สด" : "หยุด"}
        </Button>

        <select
          value={intervalSec}
          onChange={(event) => onIntervalChange(Number(event.target.value))}
          className="num h-7 cursor-pointer rounded-lg bg-secondary/70 px-1.5 text-2xs text-muted-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring"
          aria-label="ความถี่ในการรีเฟรช"
        >
          <option value={5}>5วิ</option>
          <option value={30}>30วิ</option>
          <option value={60}>60วิ</option>
        </select>

        <Button variant="outline" size="icon" onClick={onRefresh} title="รีเฟรชตอนนี้">
          <RefreshCw className={cn("h-3.5 w-3.5", refreshing && "animate-spin")} />
        </Button>

        <Button variant="outline" size="sm" onClick={onOpenPalette} title="ค้นหาด่วน">
          <Search className="mr-1 h-3.5 w-3.5" />
          <span className="num text-2xs text-muted-foreground">⌘K</span>
        </Button>

        <Button variant="outline" size="icon" onClick={onToggleTheme} title="สลับธีม">
          {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
        </Button>

        <span className="num ml-1 hidden text-2xs text-muted-foreground xl:inline">
          {lastSynced ? `อัปเดต ${new Date(lastSynced).toLocaleTimeString("en-GB", { hour12: false })}` : "ยังไม่ซิงค์"}
        </span>
      </div>
    </header>
  );
}