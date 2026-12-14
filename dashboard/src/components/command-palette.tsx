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
    { id: "overview", label: "ไปที่ ภาพรวม", icon: Gauge },
    { id: "endpoints", label: "ไปที่ เส้นทาง API", icon: Activity },
    { id: "traces", label: "ไปที่ บันทึกคำขอ", icon: ListTree },
    { id: "test", label: "ไปที่ ทดสอบอ่านค่า", icon: FlaskConical },
    { id: "devices", label: "ไปที่ อุปกรณ์และคีย์", icon: HardDrive },
  ];

  return (
    <Command.Dialog
      open={open}
      onOpenChange={onOpenChange}
      label="ค้นหาคำสั่ง"
      className="fixed left-1/2 top-24 z-50 w-[min(560px,92vw)] -translate-x-1/2 overflow-hidden rounded-xl bg-popover text-popover-foreground shadow-2xl"
    >
      <div className="bg-secondary/35 px-3.5 py-2.5">
        <Command.Input
          autoFocus
          placeholder="ค้นหาหน้า ช่วงเวลา หรือวาง Trace ID…"
          className="w-full bg-transparent text-sm outline-none placeholder:text-muted-foreground"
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
        <Command.Empty className="px-3 py-6 text-center text-xs text-muted-foreground">
          ไม่พบรายการที่ตรงกัน
        </Command.Empty>

        <Command.Group heading="นำทาง" className="px-1 py-1 [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-2xs [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wide [&_[cmdk-group-heading]]:text-muted-foreground/70">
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

        <Command.Group heading="ช่วงเวลา" className="px-1 py-1 [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-2xs [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wide [&_[cmdk-group-heading]]:text-muted-foreground/70">
          {RANGES.map((key) => (
            <Item
              key={key}
              onSelect={() => {
                onRange(key);
                onOpenChange(false);
              }}
            >
              <span className="num text-2xs text-muted-foreground">⏱</span>
              ย้อนหลัง {RANGE_LABELS[key]}
            </Item>
          ))}
        </Command.Group>

        <Command.Group heading="การทำงาน" className="px-1 py-1 [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-2xs [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wide [&_[cmdk-group-heading]]:text-muted-foreground/70">
          <Item
            onSelect={() => {
              onRefresh();
              onOpenChange(false);
            }}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            รีเฟรชข้อมูลตอนนี้
          </Item>
          <Item
            onSelect={() => {
              onToggleTheme();
              onOpenChange(false);
            }}
          >
            <Sun className="h-3.5 w-3.5" />
            <Moon className="h-3.5 w-3.5" />
            สลับธีมมืด / สว่าง
          </Item>
        </Command.Group>
      </Command.List>

      <div className="bg-secondary/35 px-3.5 py-2 text-2xs text-muted-foreground">
        Enter เพื่อเลือก · Esc เพื่อปิด · วาง Trace ID (32 ตัวอักษร) เพื่อเปิดดูทันที
      </div>
    </Command.Dialog>
  );
}

function Item({ children, onSelect }: { children: React.ReactNode; onSelect: () => void }) {
  return (
    <Command.Item
      onSelect={onSelect}
      className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-xs text-foreground aria-selected:bg-secondary"
    >
      {children}
    </Command.Item>
  );
}