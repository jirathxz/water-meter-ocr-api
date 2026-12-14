import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type VisibilityState,
} from "@tanstack/react-table";
import { ChevronDown, ChevronUp, Columns3, Search } from "lucide-react";
import { useMemo, useState } from "react";

import { CopyButton } from "@/components/copy-button";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Skeleton } from "@/components/ui";
import type { EndpointRow } from "@/lib/api";
import { cn, formatMs, formatNumber, formatPercent } from "@/lib/utils";

type ScopeFilter = "all" | "ocr" | "admin";

const NUMERIC_COLUMNS = new Set(["requests", "error_rate", "rejection_rate", "p50", "p95", "p99"]);

export function EndpointsTable({
  rows,
  loading,
  onInspectPath,
  className,
}: {
  rows: EndpointRow[];
  loading: boolean;
  onInspectPath: (path: string) => void;
  className?: string;
}) {
  const [filter, setFilter] = useState("");
  const [scope, setScope] = useState<ScopeFilter>("all");
  const [showColumns, setShowColumns] = useState(false);
  const [columnVisibility, setColumnVisibility] = useState<VisibilityState>({
    rejection_rate: true,
    p50: true,
    p99: false,
  });

  const scopedRows = useMemo(() => {
    if (scope === "ocr") return rows.filter((row) => row.path.startsWith("/api/v1/ocr"));
    if (scope === "admin") return rows.filter((row) => !row.path.startsWith("/api/v1/ocr"));
    return rows;
  }, [rows, scope]);

  const columns = useMemo<ColumnDef<EndpointRow>[]>(
    () => [
      {
        accessorKey: "path",
        header: "เส้นทาง",
        cell: ({ row }) => (
          <button
            onClick={() => onInspectPath(row.original.path)}
            className="num flex max-w-[260px] cursor-pointer items-center gap-1 text-left text-xs hover:underline"
            title="ดูบันทึกคำขอของเส้นทางนี้"
          >
            <span className="truncate">{row.original.path}</span>
            <CopyButton value={row.original.path} label="คัดลอกเส้นทางแล้ว" />
          </button>
        ),
      },
      {
        accessorKey: "requests",
        header: "คำขอ",
        cell: ({ getValue }) => <span className="num whitespace-nowrap">{formatNumber(getValue<number>())}</span>,
      },
      {
        accessorKey: "error_rate",
        header: "อัตรา 5xx",
        cell: ({ getValue }) => {
          const value = getValue<number>();
          return (
            <Badge tone={value > 0 ? "crit" : "ok"} className="num">
              {formatPercent(value)}
            </Badge>
          );
        },
      },
      {
        accessorKey: "rejection_rate",
        header: "ปฏิเสธภาพ",
        cell: ({ getValue }) => <span className="num whitespace-nowrap text-muted-foreground">{formatPercent(getValue<number>())}</span>,
      },
      {
        accessorKey: "p50",
        header: "p50",
        cell: ({ getValue }) => <span className="num">{formatMs(getValue<number>())}</span>,
      },
      {
        accessorKey: "p95",
        header: "p95",
        cell: ({ getValue }) => {
          const value = getValue<number>();
          return (
            <span className={cn("num", value > 2000 && "text-warn")}>{formatMs(value)}</span>
          );
        },
      },
      {
        accessorKey: "p99",
        header: "p99",
        cell: ({ getValue }) => <span className="num text-muted-foreground">{formatMs(getValue<number>())}</span>,
      },
    ],
    [onInspectPath],
  );

  const table = useReactTable({
    data: scopedRows,
    columns,
    state: { columnVisibility, globalFilter: filter },
    onColumnVisibilityChange: setColumnVisibility,
    onGlobalFilterChange: setFilter,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    initialState: { sorting: [{ id: "p95", desc: true }] },
  });

  const visibleCount = table.getRowModel().rows.length;

  return (
    <Card className={cn("flex min-h-0 flex-col", className)}>
      <CardHeader className="flex-wrap">
        <div className="flex items-center gap-2">
          <CardTitle>ประสิทธิภาพรายเส้นทาง</CardTitle>
          <span className="num text-2xs text-muted-foreground">{visibleCount} เส้นทาง</span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <div className="flex items-center rounded-lg bg-secondary/70 p-0.5">
            {(
              [
                { id: "all", label: "ทั้งหมด" },
                { id: "ocr", label: "OCR" },
                { id: "admin", label: "จัดการระบบ" },
              ] as const
            ).map((item) => (
              <button
                key={item.id}
                onClick={() => setScope(item.id)}
                className={cn(
                  "cursor-pointer rounded-md px-2 py-0.5 text-2xs transition-colors",
                  scope === item.id
                    ? "bg-card font-medium text-foreground"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {item.label}
              </button>
            ))}
          </div>
          <div className="relative">
            <Search className="pointer-events-none absolute left-2 top-1/2 h-3 w-3 -translate-y-1/2 text-muted-foreground" />
            <input
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              placeholder="กรองเส้นทาง"
              className="num h-7 w-36 rounded-lg bg-secondary/70 pl-6.5 pr-2 text-2xs outline-none focus-visible:ring-1 focus-visible:ring-ring sm:w-44"
            />
          </div>
          <Button variant="outline" size="sm" onClick={() => setShowColumns((open) => !open)}>
            <Columns3 className="mr-1 h-3 w-3" />
            คอลัมน์
          </Button>
        </div>
      </CardHeader>

      {showColumns && (
        <div className="mx-4 mb-2 flex flex-wrap gap-2 rounded-lg bg-secondary/50 p-2">
          {table.getAllLeafColumns().map((column) => (
            <label key={column.id} className="num flex items-center gap-1 text-2xs text-muted-foreground">
              <input
                type="checkbox"
                checked={column.getIsVisible()}
                onChange={column.getToggleVisibilityHandler()}
                className="h-3 w-3"
              />
              {column.id}
            </label>
          ))}
        </div>
      )}

      <CardContent className="flex-1 overflow-auto px-0 pb-0">
        {loading && rows.length === 0 ? (
          <div className="space-y-1 px-3 pb-3">
            {Array.from({ length: 3 }).map((_, index) => (
              <Skeleton key={index} className="h-6 w-full" />
            ))}
          </div>
        ) : visibleCount === 0 ? (
          <div className="px-3 pb-6 pt-4 text-center text-xs text-muted-foreground">
            ไม่พบเส้นทางที่เรียกใช้งานในช่วงเวลานี้
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                {table.getHeaderGroups().map((headerGroup) => (
                  <tr key={headerGroup.id} className="bg-secondary/40">
                    {headerGroup.headers.map((header) => {
                      const sorted = header.column.getIsSorted();
                      const right = NUMERIC_COLUMNS.has(header.column.id);
                      return (
                        <th
                          key={header.id}
                          onClick={header.column.getToggleSortingHandler()}
                          className={cn(
                            "cursor-pointer select-none px-3 py-1.5 text-2xs font-semibold uppercase tracking-wide text-muted-foreground first:pl-3 last:pr-4",
                            right ? "text-right" : "text-left",
                          )}
                        >
                          <span className={cn("inline-flex items-center gap-0.5", right && "justify-end")}>
                            {flexRender(header.column.columnDef.header, header.getContext())}
                            {sorted === "asc" && <ChevronUp className="h-3 w-3" />}
                            {sorted === "desc" && <ChevronDown className="h-3 w-3" />}
                          </span>
                        </th>
                      );
                    })}
                  </tr>
                ))}
              </thead>
              <tbody>
                {table.getRowModel().rows.map((row) => (
                  <tr
                    key={row.id}
                    className="group/row border-b border-border/30 last:border-0 hover:bg-secondary/35"
                  >
                    {row.getVisibleCells().map((cell) => {
                      const right = NUMERIC_COLUMNS.has(cell.column.id);
                      return (
                        <td
                          key={cell.id}
                          className={cn(
                            "px-3 py-1.5 text-xs first:pl-3 last:pr-4",
                            right && "text-right",
                          )}
                        >
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}