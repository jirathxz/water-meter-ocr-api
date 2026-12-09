import { Command } from "cmdk";
import { Activity, FlaskConical, Gauge, HardDrive, ListTree, Moon, RefreshCw, Sun } from "lucide-react";

import type { View } from "@/components/layout";
import { RANGES, RANGE_LABELS, type RangeKey } from "@/lib/api";

export function CommandPalette({
  open,
  onOpenChange,
  onNavigate,
  onRange,
  onRefresh,
  onToggleTheme,
  onOpenTrace,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onNavigate: (view: View) => void;
  onRange: (range: RangeKey) => void;
  onRefresh: () => void;
  onToggleTheme: () => void;
  onOpenTrace: (traceId: string) => void;
}) {
  const views: { id: View; label: string; icon: React.ElementType }[] = [
    { id: "overview", label: "Go to Overview", icon: Gauge },
    { id: "endpoints", label: "Go to Endpoints", icon: Activity },
    { id: "traces", label: "Go to Traces", icon: ListTree },
    { id: "test", label: "Go to Test bench", icon: FlaskConical },
    { id: "devices", label: "Go to Devices & Keys", icon: HardDrive },
  ];

  return (
    <Command.Dialog
      open={open}
      onOpenChange={onOpenChange}
      label="Command palette"
      className="fixed left-1/2 top-24 z-50 w-[min(560px,92vw)] -translate-x-1/2 overflow-hidden rounded-lg border border-border bg-popover text-popover-foreground"
    >
      <div className="border-b border-border px-3 py-2">
        <Command.Input
          autoFocus
          placeholder="Search views, ranges, or paste a trace id…"
          className="w-full bg-transparent text-[13px] outline-none placeholder:text-muted-foreground"
          onKeyDown={(event) => {
            // A 32-char hex string is treated as a trace id jump.
            const value = (event.target as HTMLInputElement).value.trim();
            if (event.key === "Enter" && /^[0-9a-f]{16,64}$/i.test(value)) {
              event.preventDefault();
              onOpenTrace(value);
              onOpenChange(false);
            }
          }}
        />
      </div>

      <Command.List className="max-h-[320px] overflow-y-auto p-1">
        <Command.Empty className="px-3 py-6 text-center text-[12px] text-muted-foreground">
          Nothing matched.
        </Command.Empty>

        <Command.Group heading="Navigate" className="px-1 py-1 [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-[10px] [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wide [&_[cmdk-group-heading]]:text-muted-foreground/70">
          {views.map(({ id, label, icon: Icon }) => (
            <Item
              key={id}
              onSelect={() => {
                onNavigate(id);
                onOpenChange(false);
              }}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </Item>
          ))}
        </Command.Group>

        <Command.Group heading="Time range" className="px-1 py-1 [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-[10px] [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wide [&_[cmdk-group-heading]]:text-muted-foreground/70">
          {RANGES.map((key) => (
            <Item
              key={key}
              onSelect={() => {
                onRange(key);
                onOpenChange(false);
              }}
            >
              <span className="num text-[11px] text-muted-foreground">⏱</span>
              Last {RANGE_LABELS[key]}
            </Item>
          ))}
        </Command.Group>

        <Command.Group heading="Actions" className="px-1 py-1 [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-[10px] [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wide [&_[cmdk-group-heading]]:text-muted-foreground/70">
          <Item
            onSelect={() => {
              onRefresh();
              onOpenChange(false);
            }}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh now
          </Item>
          <Item
            onSelect={() => {
              onToggleTheme();
              onOpenChange(false);
            }}
          >
            <Sun className="h-3.5 w-3.5" />
            <Moon className="h-3.5 w-3.5" />
            Toggle theme
          </Item>
        </Command.Group>
      </Command.List>

      <div className="border-t border-border px-3 py-1.5 text-[10px] text-muted-foreground">
        Enter to run · Esc to close · paste a 32-char trace id to open it
      </div>
    </Command.Dialog>
  );
}

function Item({ children, onSelect }: { children: React.ReactNode; onSelect: () => void }) {
  return (
    <Command.Item
      onSelect={onSelect}
      className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-[12px] text-foreground aria-selected:bg-secondary"
    >
      {children}
    </Command.Item>
  );
}